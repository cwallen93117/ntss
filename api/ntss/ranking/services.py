"""
Ranking orchestrator — the glue between the pure-Python `engine.py` and the
ORM. Walks forward month-by-month, calling engine functions per-pilot and
per-competition, and writing back to PilotRanking / Competition / Result /
Participant.

Public entry points:
    recalc(hgclass, start_date, end_date=None)  -> stats dict
    recalc_for_competition(competition)         -> stats dict (convenience)

Performance: per month, fetches all in-window results in one query, groups
by pilot in Python, runs the engine, bulk-deletes any existing snapshot for
that month, and bulk-creates the new one. With ~500 pilots and ~50 active
comps this is sub-second per month on the VM.

Idempotency: re-running recalc for the same window deletes prior PilotRanking
rows for those months and re-inserts. Comp.brought_pts / Result.ntss_pts /
Participant rows are also re-derived from current data, so re-running is
safe and produces deterministic output (modulo tied pilots' selection-order
notes in engine.py).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from dateutil.relativedelta import relativedelta
from django.db import transaction

from ntss.core.models import (
    AuditLog, Competition, Participant, Pilot, PilotRanking, Result,
)

from .engine import (
    CLASSES, ClassConfig,
    CompResult, ForeignContributor, UsContributor, PilotTotal,
    select_best_four, assign_ranks_and_brought,
    calculate_competition_brought_points,
    calculate_available_points, calculate_awarded_points,
    first_of_month,
)


def recalc(hgclass: int, start_date: date, end_date: date | None = None) -> dict:
    """
    Walk forward monthly from start_date, recomputing per-month rankings
    and any competitions ending in that month.

    `start_date` is normalized to the first of its month.
    `end_date` defaults to first-of-next-month after today (i.e. include the
    current month). Also normalized to first-of-month.
    """
    if hgclass not in CLASSES:
        raise ValueError(f'Unknown hgclass {hgclass}')
    cls = CLASSES[hgclass]

    if end_date is None:
        end_date = (date.today() + relativedelta(months=1)).replace(day=1)
    rd = first_of_month(start_date)
    end = first_of_month(end_date)

    stats = {
        'months_processed': 0,
        'pilot_rankings_written': 0,
        'comps_recomputed': 0,
        'results_updated': 0,
        'first_month': str(rd),
        'last_month': str(end),
    }

    while rd <= end:
        with transaction.atomic():
            _process_month(cls, hgclass, rd, stats)
        stats['months_processed'] += 1
        rd = rd + relativedelta(months=1)

    AuditLog.objects.create(
        actor='system', hgclass=hgclass,
        action='ranking.recalc',
        detail={'start': str(start_date), 'end': str(end_date), **stats},
    )
    return stats


def recalc_for_competition(comp: Competition) -> dict:
    """Convenience: recompute from the comp's first-of-month forward to today."""
    return recalc(comp.hgclass, first_of_month(comp.last_day))


def _process_month(cls: ClassConfig, hgclass: int, ranking_date: date, stats: dict):
    # ----- Phase A: pilot ranking for this month --------------------------
    pilots = list(
        Pilot.objects.filter(hgclass=hgclass)
                     .values('id', 'first_name', 'last_name')
    )
    if not pilots:
        return
    pilot_ids = [p['id'] for p in pilots]
    back36 = ranking_date - relativedelta(months=36)

    # Bulk-fetch in-window results across all pilots
    rows = (
        Result.objects
              .filter(hgclass=hgclass,
                      pilot_id__in=pilot_ids,
                      competition__released=True,
                      competition__last_day__gte=back36,
                      competition__last_day__lt=ranking_date)
              .values('pilot_id', 'competition_id', 'ntss_pts',
                      'competition__last_day', 'competition__foreign_comp')
    )
    by_pilot: dict[int, list[CompResult]] = defaultdict(list)
    for r in rows:
        by_pilot[r['pilot_id']].append(CompResult(
            competition_id=r['competition_id'],
            last_day=r['competition__last_day'],
            foreign=bool(r['competition__foreign_comp']),
            ntss_pts=r['ntss_pts'] or 0,
        ))

    pilot_totals: list[PilotTotal] = []
    for p in pilots:
        sel = select_best_four(by_pilot.get(p['id'], []), ranking_date)
        pilot_totals.append(PilotTotal(
            pilot_id=p['id'], total_points=sel.total_points, selection=sel,
        ))

    rankings = assign_ranks_and_brought(pilot_totals)

    # Wipe existing snapshot and bulk-insert
    PilotRanking.objects.filter(hgclass=hgclass, rank_date=ranking_date).delete()
    pr_objs = []
    for r in rankings:
        if r.total_points == 0:
            continue  # Don't pollute snapshots with zero-point pilots
        pr = PilotRanking(
            hgclass=hgclass, rank_date=ranking_date,
            pilot_id=r.pilot_id, rank=r.rank, points=r.total_points,
        )
        for slot in range(4):
            cid, cpts = r.selection.comps[slot]
            if cid:
                setattr(pr, f'comp{slot+1}_id', cid)
                setattr(pr, f'comp{slot+1}_pts', cpts)
        pr_objs.append(pr)
    PilotRanking.objects.bulk_create(pr_objs, batch_size=500)
    stats['pilot_rankings_written'] += len(pr_objs)

    # Pilot caches: brought-points + name lookup for Phase B
    pilot_brought = {r.pilot_id: r.brought_pts for r in rankings}
    pilot_lookup = {p['id']: p for p in pilots}

    # Also denormalize the latest selection back onto the Pilot row (legacy
    # `pilots.points` + comp1..4 fields). Useful for the public pilot detail.
    if ranking_date == _latest_planned_month(ranking_date):
        _denormalize_pilots(hgclass, rankings)

    # ----- Phase B: competitions ending this month ------------------------
    next_month = ranking_date + relativedelta(months=1)
    comps = list(
        Competition.objects
                   .filter(hgclass=hgclass, released=True,
                           last_day__gte=ranking_date,
                           last_day__lt=next_month)
    )
    for comp in comps:
        _recompute_competition(comp, cls, pilot_brought, pilot_lookup, stats)


def _latest_planned_month(rd: date) -> date:
    """The most recent first-of-month <= today (or rd if rd is later)."""
    today_first = date.today().replace(day=1)
    return today_first if rd >= today_first else rd


def _denormalize_pilots(hgclass: int, rankings: list) -> None:
    """
    Update `pilots.points` and `pilots.compN_id/compN_pts` to the most-recent
    snapshot. Mirrors the legacy denorm so the pilot detail page can show
    "current top-4" without joining pilotrankings.
    """
    for r in rankings:
        update = {'points': r.total_points if r.total_points > 0 else None}
        for slot in range(4):
            cid, cpts = r.selection.comps[slot]
            update[f'comp{slot+1}_id'] = cid or None
            update[f'comp{slot+1}_pts'] = cpts or None
        Pilot.objects.filter(pk=r.pilot_id).update(**update)


def _recompute_competition(
    comp: Competition, cls: ClassConfig,
    pilot_brought: dict[int, int], pilot_lookup: dict[int, dict],
    stats: dict,
):
    # Foreign participants — never change between recalcs (their FAI ranking
    # was locked when they were entered)
    foreign_rows = list(
        Participant.objects
                   .filter(competition=comp, pilot__isnull=True)
                   .values('civl_id', 'civl_name', 'points')
    )
    foreign_contribs = [
        ForeignContributor(civl_id=f['civl_id'] or 0,
                           civl_name=f['civl_name'] or '',
                           points=f['points'] or 0)
        for f in foreign_rows
    ]

    # US contributors derived from Result rows + current pilot brought-points
    us_results = list(
        Result.objects.filter(competition=comp)
                      .values('id', 'pilot_id', 'position', 'score')
    )
    us_contribs: list[UsContributor] = []
    for r in us_results:
        p = pilot_lookup.get(r['pilot_id'])
        if not p:
            continue
        us_contribs.append(UsContributor(
            pilot_id=r['pilot_id'],
            first_name=p['first_name'], last_name=p['last_name'],
            points=pilot_brought.get(r['pilot_id'], 0),
        ))

    brought, ntss_pilots_text = calculate_competition_brought_points(
        foreign_contribs, us_contribs, comp.foreign_comp, cls,
    )
    Competition.objects.filter(pk=comp.pk).update(
        brought_pts=brought, ntss_pilots=ntss_pilots_text,
        pilots=len(foreign_contribs) + len(us_contribs),
    )
    stats['comps_recomputed'] += 1

    # Refresh the Participant rows for US pilots (foreign rows untouched)
    Participant.objects.filter(competition=comp, pilot__isnull=False).delete()
    Participant.objects.bulk_create([
        Participant(competition=comp, pilot_id=u.pilot_id,
                    civl_id=None, civl_name='', points=u.points)
        for u in us_contribs
    ])

    # Per-result NTSS points
    avail = calculate_available_points(brought, comp.sum_task_win, comp.winner_score, cls)
    for r in us_results:
        awarded = calculate_awarded_points(
            avail_pts=avail,
            pilot_score=r['score'],
            pilot_position=r['position'],
            winner_score=comp.winner_score,
            cls=cls,
        )
        Result.objects.filter(pk=r['id']).update(ntss_pts=awarded)
        stats['results_updated'] += 1
