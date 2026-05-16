"""
Approve a submission: materialize the Competition + Pilot + Result rows
in the core tables, link back to the submission.

Pilot matching:
  1. by civl_id if the row has one
  2. by (last_name, first_name, hgclass) case-insensitive
  3. else create a new pilot
"""
from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from ntss.core.models import (
    AuditLog, Competition, GliderClass, Pilot, Result,
)


def _find_or_create_pilot(row: dict, hgclass: int) -> Pilot:
    civl_id = row.get('civl_id')
    first = (row.get('first_name') or '').strip()
    last = (row.get('last_name') or '').strip()

    if civl_id:
        p = Pilot.objects.filter(hgclass=hgclass, civl_id=civl_id).first()
        if p:
            return p
    if first and last:
        p = (Pilot.objects.filter(hgclass=hgclass, first_name__iexact=first,
                                  last_name__iexact=last).first())
        if p:
            return p
    return Pilot.objects.create(
        hgclass=hgclass,
        civl_id=civl_id,
        first_name=first,
        last_name=last,
        search_term=f'{first} {last}'.strip().lower(),
    )


@transaction.atomic
def approve_submission(submission, *, reviewer: str) -> Competition:
    """
    Idempotent: re-approving an already-approved submission no-ops.
    Returns the linked Competition.
    """
    from .models import Submission, SubmissionState
    if submission.state == SubmissionState.APPROVED and submission.created_competition:
        return submission.created_competition

    if submission.state != SubmissionState.PENDING:
        raise ValueError(f'Cannot approve a {submission.state} submission')

    comp = Competition.objects.create(
        hgclass=submission.hgclass,
        title=submission.title,
        first_day=submission.first_day,
        last_day=submission.last_day,
        foreign_comp=submission.foreign_comp,
        civl_id=submission.civl_id,
        sum_task_win=submission.sum_task_win,
        winner_score=submission.winner_score,
        notes=submission.notes,
        released=True,  # Approved submissions are auto-released
    )

    rows = submission.payload.get('results', []) or []
    results_created = 0
    for row in rows:
        pilot = _find_or_create_pilot(row, submission.hgclass)
        try:
            position = int(row.get('position') or 0)
            score = int(row.get('score') or 0)
        except (TypeError, ValueError):
            continue
        if position <= 0:
            continue
        Result.objects.update_or_create(
            competition=comp, pilot=pilot,
            defaults={
                'hgclass': submission.hgclass,
                'position': position,
                'score': score,
                'ntss_pts': 0,  # Filled by recalc later
            },
        )
        results_created += 1

    # Update competition pilots count
    comp.pilots = results_created
    comp.save(update_fields=['pilots'])

    submission.state = SubmissionState.APPROVED
    submission.created_competition = comp
    submission.reviewed_at = timezone.now()
    submission.reviewer = reviewer
    submission.save()

    AuditLog.objects.create(
        actor=reviewer,
        hgclass=submission.hgclass,
        action='submission.approved',
        target_type='submission',
        target_id=str(submission.id),
        detail={'competition_id': comp.id, 'results_created': results_created},
    )

    # Trigger recalc from the comp's month forward. Synchronous for now;
    # this is the right place to swap in an RQ enqueue once submissions
    # get bigger or organizer-driven concurrency becomes a concern.
    from ntss.ranking.services import recalc_for_competition
    recalc_stats = recalc_for_competition(comp)
    AuditLog.objects.create(
        actor=reviewer, hgclass=submission.hgclass,
        action='ranking.recalc.post-approve',
        target_type='competition', target_id=str(comp.id),
        detail=recalc_stats,
    )
    return comp


@transaction.atomic
def reject_submission(submission, *, reviewer: str, reason: str) -> None:
    from .models import SubmissionState
    if submission.state != SubmissionState.PENDING:
        raise ValueError(f'Cannot reject a {submission.state} submission')
    submission.state = SubmissionState.REJECTED
    submission.reject_reason = reason
    submission.reviewed_at = timezone.now()
    submission.reviewer = reviewer
    submission.save()
    AuditLog.objects.create(
        actor=reviewer,
        hgclass=submission.hgclass,
        action='submission.rejected',
        target_type='submission',
        target_id=str(submission.id),
        detail={'reason': reason},
    )
