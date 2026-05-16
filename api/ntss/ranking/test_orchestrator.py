"""
Integration test for the ranking orchestrator. Exercises Phase A + Phase B
across a multi-month walk against the real ORM.
"""
from datetime import date

from django.test import TransactionTestCase

from ntss.core.models import (
    Competition, GliderClass, Pilot, PilotRanking, Result,
)
from ntss.ranking.services import recalc


class TestRecalcOrchestrator(TransactionTestCase):
    """
    Scenario:
      - 3 pilots: Adams, Brown, Cohen
      - 1 domestic comp ending 2026-04-15: Adams=1st(945), Brown=2nd(900), Cohen=3rd(800)
      - winner_score=945, sum_task_win=2820 (full validity)

    After recalc starting 2026-04-01 to 2026-06-01:
      - Phase B (April): comp brought_pts hits MINPTS=300 floor (pilots have
        no prior history so each brings 0 → top-15 sum=0 → max(0, 300)=300).
        Per-result ntss_pts:
          Adams: 300 * 945/945 = 300
          Brown: 300 * 900/945 = 285.7 → php_round → 286
          Cohen: 300 * 800/945 = 254.0 → 254
      - Phase A (May): each pilot has 1 in-window result; ranks reflect ntss_pts.
        Rank 1: Adams (300), Rank 2: Brown (286), Rank 3: Cohen (254).
    """
    def setUp(self):
        self.cls = GliderClass.PARAGLIDING
        self.adams = Pilot.objects.create(hgclass=self.cls, first_name='Anna', last_name='Adams')
        self.brown = Pilot.objects.create(hgclass=self.cls, first_name='Bob',  last_name='Brown')
        self.cohen = Pilot.objects.create(hgclass=self.cls, first_name='Cal',  last_name='Cohen')
        self.comp = Competition.objects.create(
            hgclass=self.cls, title='Test Open 2026',
            first_day=date(2026, 4, 10), last_day=date(2026, 4, 15),
            foreign_comp=False, sum_task_win=2820, winner_score=945,
            released=True,
        )
        Result.objects.create(hgclass=self.cls, competition=self.comp, pilot=self.adams,
                              position=1, score=945, ntss_pts=0)
        Result.objects.create(hgclass=self.cls, competition=self.comp, pilot=self.brown,
                              position=2, score=900, ntss_pts=0)
        Result.objects.create(hgclass=self.cls, competition=self.comp, pilot=self.cohen,
                              position=3, score=800, ntss_pts=0)

    def test_recalc_writes_rankings_and_awards_points(self):
        stats = recalc(self.cls, date(2026, 4, 1), date(2026, 6, 1))

        self.assertEqual(stats['comps_recomputed'], 1)
        self.assertEqual(stats['results_updated'], 3)
        self.assertGreaterEqual(stats['months_processed'], 2)

        # Comp brought_pts should have hit MINPTS=300 floor
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.brought_pts, 300)
        self.assertEqual(self.comp.pilots, 3)

        # Per-result ntss_pts
        adams_r = Result.objects.get(competition=self.comp, pilot=self.adams)
        brown_r = Result.objects.get(competition=self.comp, pilot=self.brown)
        cohen_r = Result.objects.get(competition=self.comp, pilot=self.cohen)
        self.assertEqual(adams_r.ntss_pts, 300)  # 300 * 945/945 = 300
        self.assertEqual(brown_r.ntss_pts, 286)  # 300 * 900/945 = 285.71 -> php_round 286
        self.assertEqual(cohen_r.ntss_pts, 254)  # 300 * 800/945 = 253.97 -> 254

        # May 1 ranking should reflect those points (April comp now in window)
        may_rankings = (
            PilotRanking.objects
                        .filter(hgclass=self.cls, rank_date=date(2026, 5, 1))
                        .order_by('rank')
        )
        self.assertEqual(may_rankings.count(), 3)
        rows = list(may_rankings)
        self.assertEqual(rows[0].pilot_id, self.adams.id)
        self.assertEqual(rows[0].points, 300)
        self.assertEqual(rows[0].rank, 1)
        self.assertEqual(rows[1].pilot_id, self.brown.id)
        self.assertEqual(rows[1].points, 286)
        self.assertEqual(rows[2].pilot_id, self.cohen.id)
        self.assertEqual(rows[2].points, 254)

    def test_recalc_idempotent(self):
        recalc(self.cls, date(2026, 4, 1), date(2026, 6, 1))
        adams_after_1st = Result.objects.get(competition=self.comp, pilot=self.adams).ntss_pts
        ranks_after_1st = PilotRanking.objects.filter(hgclass=self.cls).count()

        recalc(self.cls, date(2026, 4, 1), date(2026, 6, 1))
        self.assertEqual(Result.objects.get(competition=self.comp, pilot=self.adams).ntss_pts, adams_after_1st)
        self.assertEqual(PilotRanking.objects.filter(hgclass=self.cls).count(), ranks_after_1st)
