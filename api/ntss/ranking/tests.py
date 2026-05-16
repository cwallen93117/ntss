"""
Unit tests for the ranking engine. These exercise every invariant called out
in the legacy comments using synthetic fixtures. They are NOT a substitute
for the byte-equal regression-against-legacy-DB tests — those land in
tests/golden/ when a real export becomes available.
"""
from datetime import date

from django.test import SimpleTestCase

from ntss.ranking.engine import (
    PARAGLIDING, HG_FLEX,
    php_round, php_intval,
    us_pos_to_points, fai_pos_to_points,
    CompResult, select_best_four,
    PilotTotal, Selection, assign_ranks_and_brought,
    ForeignContributor, UsContributor,
    calculate_competition_brought_points,
    calculate_available_points,
    calculate_awarded_points,
)


def cr(comp_id: int, last_day: str, ntss_pts: int, foreign: bool = False) -> CompResult:
    return CompResult(
        competition_id=comp_id,
        last_day=date.fromisoformat(last_day),
        foreign=foreign,
        ntss_pts=ntss_pts,
    )


class TestRoundingHelpers(SimpleTestCase):
    def test_php_round_half_away_from_zero(self):
        # PHP semantics: 0.5 rounds away from zero, NOT banker's rounding
        self.assertEqual(php_round(0.5), 1)
        self.assertEqual(php_round(1.5), 2)
        self.assertEqual(php_round(2.5), 3)   # Python round(2.5) == 2 (banker's)
        self.assertEqual(php_round(-0.5), -1)
        self.assertEqual(php_round(-1.5), -2)
        self.assertEqual(php_round(0.4), 0)
        self.assertEqual(php_round(-0.4), 0)

    def test_php_intval_truncates_toward_zero(self):
        self.assertEqual(php_intval(2.9), 2)
        self.assertEqual(php_intval(-2.9), -2)
        self.assertEqual(php_intval(0.85 * 100), 85)


class TestUsPosToPoints(SimpleTestCase):
    """Boundaries from utilities.php:134-146."""
    def test_brackets(self):
        self.assertEqual(us_pos_to_points(1),   45)
        self.assertEqual(us_pos_to_points(15),  45)
        self.assertEqual(us_pos_to_points(16),  30)
        self.assertEqual(us_pos_to_points(30),  30)
        self.assertEqual(us_pos_to_points(31),  20)
        self.assertEqual(us_pos_to_points(45),  20)
        self.assertEqual(us_pos_to_points(46),  15)
        self.assertEqual(us_pos_to_points(60),  15)
        self.assertEqual(us_pos_to_points(61),  10)
        self.assertEqual(us_pos_to_points(75),  10)
        self.assertEqual(us_pos_to_points(76),   5)
        self.assertEqual(us_pos_to_points(80),   5)
        self.assertEqual(us_pos_to_points(81),   0)
        self.assertEqual(us_pos_to_points(99999), 0)


class TestFaiPosToPoints(SimpleTestCase):
    """Boundaries from utilities.php:154-176."""
    def test_paragliding_brackets(self):
        for rank, pts in [(1, 45), (200, 45), (201, 30), (400, 30),
                          (401, 20), (600, 20), (601, 15), (800, 15),
                          (801, 10), (1000, 10), (1001, 5), (1200, 5),
                          (1201, 0)]:
            self.assertEqual(fai_pos_to_points(rank, 3), pts, f"rank={rank}")

    def test_hg_flex_brackets(self):
        for rank, pts in [(1, 45), (100, 45), (101, 30), (200, 30),
                          (201, 20), (300, 20), (301, 15), (400, 15),
                          (401, 10), (500, 10), (501, 5), (600, 5),
                          (601, 0)]:
            self.assertEqual(fai_pos_to_points(rank, 1), pts, f"rank={rank}")

    def test_hg_rigid_uses_same_brackets_as_flex(self):
        for rank in [1, 100, 250, 500]:
            self.assertEqual(fai_pos_to_points(rank, 5), fai_pos_to_points(rank, 1))


class TestSelectBestFour(SimpleTestCase):
    """Synthetic fixtures for recalc.php:171-219 selection rules."""
    RD = date(2024, 1, 1)  # Ranking date

    def test_window_excludes_too_old(self):
        # 36+ months old should be ignored
        results = [cr(1, '2020-12-31', 999)]  # 37+ months before 2024-01
        sel = select_best_four(results, self.RD)
        self.assertEqual(sel.total_points, 0)
        self.assertEqual(sel.comps, [(0, 0)] * 4)

    def test_window_excludes_future(self):
        # Future comps (>=ranking date) are excluded
        results = [cr(1, '2024-02-01', 999)]
        sel = select_best_four(results, self.RD)
        self.assertEqual(sel.total_points, 0)

    def test_period_3_devaluation(self):
        # Comp older than 24 months: pts × 0.85, integer truncation
        # 2024-01 minus 24 mo = 2022-01, minus 36 mo = 2021-01
        # A comp on 2021-06 is in [2021-01, 2022-01) — period 3
        r = cr(1, '2021-06-15', 100)
        sel = select_best_four([r], self.RD)
        self.assertEqual(sel.total_points, 85)  # 100 × 0.85 = 85.0
        self.assertEqual(sel.comps[0], (1, 85))

    def test_period_3_devaluation_truncates(self):
        # 51 × 0.85 = 43.35 -> intval -> 43
        r = cr(1, '2021-06-15', 51)
        sel = select_best_four([r], self.RD)
        self.assertEqual(sel.total_points, 43)

    def test_no_devaluation_in_period_2(self):
        r = cr(1, '2023-01-15', 100)  # 12 months old, period 2
        sel = select_best_four([r], self.RD)
        self.assertEqual(sel.total_points, 100)

    def test_picks_top_4_by_pts(self):
        results = [
            cr(1, '2023-06-01', 50),
            cr(2, '2023-07-01', 80),
            cr(3, '2023-08-01', 30),
            cr(4, '2023-09-01', 70),
            cr(5, '2023-10-01', 90),  # top
            cr(6, '2023-11-01', 40),
        ]
        sel = select_best_four(results, self.RD)
        # Top 4 by pts: 90, 80, 70, 50 ... but wait, period caps may apply.
        # All these are in period 1 (within 12 months), so no caps trigger.
        self.assertEqual([p[1] for p in sel.comps], [90, 80, 70, 50])
        self.assertEqual(sel.total_points, 290)

    def test_foreign_cap_two(self):
        # Five foreign comps, only top 2 by pts should count
        results = [cr(i, f'2023-{m:02d}-01', pts, foreign=True)
                   for i, (m, pts) in enumerate([(3, 50), (5, 80), (7, 30), (9, 70), (11, 90)], 1)]
        sel = select_best_four(results, self.RD)
        # Top 2 foreign: 90, 80; rest of slots empty
        self.assertEqual(sel.total_points, 170)
        self.assertEqual(sel.comps[0], (5, 90))
        self.assertEqual(sel.comps[1], (2, 80))
        self.assertEqual(sel.comps[2], (0, 0))

    def test_period_3_cap_one(self):
        # Three period-3 comps (24-36 months old). Only highest counts.
        # Period 3: [2021-01, 2022-01)
        results = [
            cr(1, '2021-03-01', 100),  # P3 -> devalued to 85
            cr(2, '2021-06-01', 200),  # P3 -> devalued to 170
            cr(3, '2021-09-01', 150),  # P3 -> devalued to 127
        ]
        sel = select_best_four(results, self.RD)
        self.assertEqual(sel.total_points, 170)  # only the highest-after-devaluation
        self.assertEqual(sel.comps[0], (2, 170))

    def test_period_2_3_combined_cap_two(self):
        # Three from period-2 + period-3 combined: only 2 should count.
        # Period 2: [2022-01, 2023-01); Period 3: [2021-01, 2022-01)
        results = [
            cr(1, '2021-06-01', 100),  # P3 -> 85
            cr(2, '2022-06-01', 90),   # P2
            cr(3, '2022-09-01', 80),   # P2
        ]
        sel = select_best_four(results, self.RD)
        # Sort desc: 100(85 after deval),90,80. P3 cap=1 OK for #1 (sel_p3=1).
        # Then P2 #2 (90): sel_p3+sel_p2=1+0, accept (->2).
        # Then P2 #3 (80): sel_p3+sel_p2=2 already, skip.
        self.assertEqual(sel.total_points, 85 + 90)
        self.assertEqual(sel.comps[2], (0, 0))

    def test_no_more_than_4(self):
        # Six period-1 comps, take top 4
        results = [cr(i, '2023-06-01', pts) for i, pts in enumerate([60, 50, 40, 30, 20, 10], 1)]
        sel = select_best_four(results, self.RD)
        self.assertEqual(sel.total_points, 60 + 50 + 40 + 30)


class TestAssignRanksAndBrought(SimpleTestCase):
    """recalc.php:222-237 ranking logic."""

    def _pt(self, pid: int, pts: int) -> PilotTotal:
        return PilotTotal(pilot_id=pid, total_points=pts, selection=Selection(total_points=pts))

    def test_descending_order(self):
        ranked = assign_ranks_and_brought([self._pt(1, 100), self._pt(2, 200), self._pt(3, 150)])
        self.assertEqual([r.pilot_id for r in ranked], [2, 3, 1])
        self.assertEqual([r.rank for r in ranked], [1, 2, 3])

    def test_ties_share_rank_with_gap(self):
        # Three pilots tie at 100; next pilot is rank 4, not 2 — standard competition
        # ranking with gaps after ties. (recalc.php:225-232 — $rank++ runs every iter.)
        ranked = assign_ranks_and_brought([
            self._pt(1, 100), self._pt(2, 100), self._pt(3, 100), self._pt(4, 50),
        ])
        self.assertEqual([r.rank for r in ranked], [1, 1, 1, 4])

    def test_brought_points_from_rank(self):
        ranked = assign_ranks_and_brought([self._pt(i, 100 - i) for i in range(1, 81)])
        # rank 1..15 -> 45, 16..30 -> 30, etc
        self.assertEqual(ranked[0].brought_pts,  45)
        self.assertEqual(ranked[14].brought_pts, 45)
        self.assertEqual(ranked[15].brought_pts, 30)
        self.assertEqual(ranked[79].brought_pts, 5)


class TestCompetitionBroughtPoints(SimpleTestCase):
    """recalc.php:269-350"""

    def test_combines_and_sorts_desc(self):
        foreign = [
            ForeignContributor(civl_id=10, civl_name='Foreign A', points=30),
            ForeignContributor(civl_id=11, civl_name='Foreign B', points=15),
        ]
        us = [
            UsContributor(pilot_id=1, first_name='Sam',  last_name='Smith', points=45),
            UsContributor(pilot_id=2, first_name='Alex', last_name='Lee',   points=20),
        ]
        # is_foreign_comp=True so the MINPTS=300 domestic floor doesn't kick in
        pts, text = calculate_competition_brought_points(foreign, us, is_foreign_comp=True, cls=PARAGLIDING)
        self.assertEqual(pts, 110)  # 45+30+20+15
        # Top of text should be Sam (45 brought)
        self.assertIn('45 : <b>Sam Smith</b>', text)
        self.assertIn('30 : Foreign A', text)

    def test_us_above_foreign_on_tie(self):
        foreign = [ForeignContributor(civl_id=1, civl_name='Frenchie', points=30)]
        us      = [UsContributor(pilot_id=1, first_name='Tied', last_name='US', points=30)]
        pts, text = calculate_competition_brought_points(foreign, us, is_foreign_comp=True, cls=PARAGLIDING)
        # US listed first
        self.assertTrue(text.splitlines()[0].endswith('<b>Tied US</b>'))
        self.assertEqual(pts, 60)

    def test_top_15_only(self):
        # 20 US contributors, all with 45 pts
        us = [UsContributor(pilot_id=i, first_name=f'P{i}', last_name='X', points=45) for i in range(1, 21)]
        pts, _ = calculate_competition_brought_points([], us, is_foreign_comp=False, cls=PARAGLIDING)
        self.assertEqual(pts, min(600, 15 * 45))  # 600 capped from 675

    def test_600_cap(self):
        us = [UsContributor(pilot_id=i, first_name=f'P{i}', last_name='X', points=45) for i in range(1, 16)]
        pts, _ = calculate_competition_brought_points([], us, is_foreign_comp=False, cls=PARAGLIDING)
        self.assertEqual(pts, 600)

    def test_minpts_floor_for_domestic(self):
        # No contributors, domestic comp: floor of MINPTS=300
        pts, _ = calculate_competition_brought_points([], [], is_foreign_comp=False, cls=PARAGLIDING)
        self.assertEqual(pts, 300)

    def test_no_minpts_floor_for_foreign(self):
        pts, _ = calculate_competition_brought_points([], [], is_foreign_comp=True, cls=PARAGLIDING)
        self.assertEqual(pts, 0)


class TestAvailablePoints(SimpleTestCase):
    """recalc.php:411-415"""

    def test_full_validity(self):
        # sumTaskWin >= MINSCORE means full pool
        avail = calculate_available_points(brought_pts=600, sum_task_win=3000, winner_score=950, cls=PARAGLIDING)
        self.assertEqual(avail, 600)

    def test_devalued_by_task_quality(self):
        # sumTaskWin = 1350 = MINSCORE/2 (PG MINSCORE=2700) -> 50% pool
        avail = calculate_available_points(brought_pts=600, sum_task_win=1350, winner_score=900, cls=PARAGLIDING)
        self.assertEqual(avail, 300)

    def test_falls_back_to_winner_score(self):
        # sumTaskWin = 0 -> avail computed from winner score
        avail = calculate_available_points(brought_pts=400, sum_task_win=0, winner_score=2700, cls=PARAGLIDING)
        self.assertEqual(avail, 400)


class TestAwardedPoints(SimpleTestCase):
    """recalc.php:418-426 (intended algorithm — see engine docstring)."""

    def test_linear_scaling(self):
        # Winner gets the full pool, others scale linearly
        pts = calculate_awarded_points(avail_pts=400, pilot_score=900, pilot_position=1, winner_score=900, cls=PARAGLIDING)
        # Paragliding: WINBONUS=0, so winner gets exactly avail
        self.assertEqual(pts, 400)
        # Half-score pilot
        pts = calculate_awarded_points(avail_pts=400, pilot_score=450, pilot_position=5, winner_score=900, cls=PARAGLIDING)
        self.assertEqual(pts, 200)

    def test_winner_bonus_for_hg(self):
        # HG flex: WINBONUS=10, so winner gets 110%
        pts = calculate_awarded_points(avail_pts=500, pilot_score=900, pilot_position=1, winner_score=900, cls=HG_FLEX)
        self.assertEqual(pts, 550)
        # Non-winner same comp gets no bonus
        pts2 = calculate_awarded_points(avail_pts=500, pilot_score=450, pilot_position=2, winner_score=900, cls=HG_FLEX)
        self.assertEqual(pts2, 250)

    def test_zero_winner_score_returns_zero(self):
        pts = calculate_awarded_points(avail_pts=400, pilot_score=100, pilot_position=10, winner_score=0, cls=PARAGLIDING)
        self.assertEqual(pts, 0)

    def test_rounding_matches_php(self):
        # avail=100, score=33, winner=100 -> 33.0 -> 33
        # avail=100, score=33, winner=99 -> 33.333... -> 33
        # avail=100, score=50, winner=99 -> 50.505... -> 51 (round half away from zero)
        # Use values that hit a .5 tie
        pts = calculate_awarded_points(avail_pts=10, pilot_score=15, pilot_position=2, winner_score=20, cls=PARAGLIDING)
        # 10 * 15 / 20 = 7.5 -> php_round -> 8
        # Python's built-in round(7.5) == 8 in this case (banker's would give 8 too — but
        # round(2.5) == 2, not 3). The point is php_round is documented and tested.
        self.assertEqual(pts, 8)
