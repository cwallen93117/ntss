"""
Merge duplicate Pilot rows that arose during scraping.

Causes of duplicates:
  - The earlier seed_from_finals load created Pilot rows with one set of
    legacy IDs (matching legacy pilots.id at the time those finals.html
    files were written, 2009-2014).
  - The live scrape (ntss.ushpa.aero) creates Pilot rows with current
    legacy IDs, which may differ for the same person if the legacy DB
    re-keyed.
  - Comp-result rows create Pilot rows by name when no anchor was present
    (the live competition.php has plain names without IDs).

Strategy: group Pilot rows by (hgclass, lower(last_name), lower(first_name)).
For each group with size > 1, pick a canonical row (lowest id) and merge
the others into it. Foreign-key references in Result, Participant, and
PilotRanking are re-pointed to the canonical id; the others are deleted.

PilotRanking has UniqueConstraint(hgclass, rank_date, pilot) — if both
pilots have a row for the same snapshot date, the duplicate is dropped
(rather than violate uniqueness). The canonical rank is treated as truth.

Usage:
    python manage.py dedupe_pilots             # all classes
    python manage.py dedupe_pilots --hgclass 3 # paragliding only
    python manage.py dedupe_pilots --dry-run   # show what would change
"""
from __future__ import annotations

from collections import defaultdict

from django.core.management.base import BaseCommand
from django.db import transaction

from ntss.core.models import (
    AuditLog, GliderClass, Participant, Pilot, PilotRanking, Result,
)


class Command(BaseCommand):
    help = 'Merge duplicate Pilot rows by (hgclass, lower(last), lower(first)).'

    def add_arguments(self, parser):
        parser.add_argument('--hgclass', type=int, choices=[1, 3, 5])
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        classes = [opts['hgclass']] if opts['hgclass'] else [1, 3, 5]
        total_merged = 0
        total_groups = 0

        for cls in classes:
            self.stdout.write(self.style.HTTP_INFO(f'\n=== Class {cls} ==='))
            groups: dict[tuple[str, str], list[Pilot]] = defaultdict(list)
            for p in Pilot.objects.filter(hgclass=cls).only('id', 'first_name', 'last_name'):
                key = ((p.last_name or '').strip().lower(),
                       (p.first_name or '').strip().lower())
                if not key[0] and not key[1]:
                    continue  # blank names — leave alone
                groups[key].append(p)

            dupes = {k: ps for k, ps in groups.items() if len(ps) > 1}
            self.stdout.write(f'  {len(dupes)} duplicate groups, '
                              f'{sum(len(ps) - 1 for ps in dupes.values())} extra rows')

            for (last, first), pilots in dupes.items():
                pilots.sort(key=lambda p: p.id)
                canonical = pilots[0]
                duplicates = pilots[1:]
                dup_ids = [d.id for d in duplicates]

                self.stdout.write(
                    f'  {first} {last}: keep #{canonical.id}, merge {dup_ids}'
                )
                if opts['dry_run']:
                    continue

                with transaction.atomic():
                    # Re-point Result rows
                    Result.objects.filter(pilot_id__in=dup_ids).update(pilot_id=canonical.id)
                    # Re-point Participant rows
                    Participant.objects.filter(pilot_id__in=dup_ids).update(pilot_id=canonical.id)

                    # PilotRanking has UniqueConstraint(hgclass, rank_date, pilot).
                    # Merge carefully: for each (rank_date) where canonical
                    # already has a row, delete the duplicate's row first.
                    canonical_dates = set(
                        PilotRanking.objects
                                    .filter(pilot=canonical)
                                    .values_list('rank_date', flat=True)
                    )
                    PilotRanking.objects.filter(
                        pilot_id__in=dup_ids, rank_date__in=canonical_dates,
                    ).delete()
                    PilotRanking.objects.filter(pilot_id__in=dup_ids).update(
                        pilot_id=canonical.id,
                    )

                    # Carry over civl_id if the canonical didn't have one
                    if not canonical.civl_id:
                        for d in duplicates:
                            if d.civl_id:
                                canonical.civl_id = d.civl_id
                                canonical.save(update_fields=['civl_id'])
                                break

                    Pilot.objects.filter(id__in=dup_ids).delete()
                    total_merged += len(dup_ids)
                    total_groups += 1

        self.stdout.write(self.style.SUCCESS(
            f'\nMerged {total_merged} duplicate Pilot rows across {total_groups} groups.'
        ))
        if not opts['dry_run']:
            AuditLog.objects.create(
                actor='system', action='pilot.dedupe',
                detail={'merged_count': total_merged, 'groups': total_groups, 'classes': classes},
            )
