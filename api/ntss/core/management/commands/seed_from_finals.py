"""
Seed the database with parsed legacy yearly finals.html files.

Each file gives us:
  - Competitions with title, brought_pts, US/foreign flag, year
  - Pilots (legacy IDs preserved)
  - PilotRanking snapshots (rank_date = December 31 of that year)

Usage:
    python manage.py seed_from_finals /path/to/dir/with/_finals.html

This is a one-shot bootstrap to give the public site something to render
until the organizer-upload flow generates new data.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ntss.core.models import (
    GliderClass, Competition, Pilot, PilotRanking,
)
from ntss.legacy.finals_parser import parse_finals_html


def _split_name(name: str) -> tuple[str, str]:
    """'Josh Cohn' -> ('Josh', 'Cohn'). 'Foo Bar Baz' -> ('Foo Bar', 'Baz')."""
    parts = name.strip().split()
    if not parts:
        return ('', '')
    if len(parts) == 1:
        return (parts[0], '')
    return (' '.join(parts[:-1]), parts[-1])


class Command(BaseCommand):
    help = 'Seed pilots/competitions/rankings from legacy yearly _finals.html.'

    def add_arguments(self, parser):
        parser.add_argument('dir', help='Directory containing *_finals.html')
        parser.add_argument('--hgclass', type=int, default=GliderClass.PARAGLIDING,
                            help='Glider class to assign (default: paragliding=3)')
        parser.add_argument('--wipe', action='store_true',
                            help='Truncate Competition/Pilot/PilotRanking before seeding')

    @transaction.atomic
    def handle(self, *args, **opts):
        d = Path(opts['dir'])
        if not d.is_dir():
            raise CommandError(f'Not a directory: {d}')
        files = sorted(d.glob('*_finals.html'))
        if not files:
            raise CommandError(f'No *_finals.html in {d}')
        self.stdout.write(self.style.HTTP_INFO(f'Found {len(files)} files: {[f.name for f in files]}'))

        cls = opts['hgclass']

        if opts['wipe']:
            self.stdout.write(self.style.WARNING('Wiping rankings + comps + pilots...'))
            PilotRanking.objects.filter(hgclass=cls).delete()
            Competition.objects.filter(hgclass=cls).delete()
            Pilot.objects.filter(hgclass=cls).delete()

        # Two-pass: collect everything across all files, then insert
        # to handle pilots and comps that appear in multiple years.
        all_comps: dict[int, dict] = {}  # legacy_id -> {title, brought_pts, is_us, year}
        all_pilots: dict[int, str] = {}  # legacy_id -> name
        per_year_rankings: list[tuple[int, list]] = []

        for f in files:
            parsed = parse_finals_html(f)
            for c in parsed.competitions:
                # Most-recent occurrence wins for brought_pts (legacy may have re-scored)
                all_comps[c.legacy_id] = {
                    'title': c.title,
                    'brought_pts': c.brought_pts,
                    'is_us': c.is_us,
                    'year': c.year or parsed.year,
                }
            for r in parsed.rankings:
                all_pilots.setdefault(r.pilot_id, r.name)
            per_year_rankings.append((parsed.year, parsed.rankings))
            self.stdout.write(
                f'  {f.name}: {len(parsed.competitions)} comps, {len(parsed.rankings)} pilots'
            )

        # --- Insert competitions
        comp_objs = []
        for legacy_id, data in all_comps.items():
            year = data['year']
            comp_objs.append(Competition(
                id=legacy_id,
                hgclass=cls,
                title=data['title'],
                first_day=date(year, 1, 1),
                last_day=date(year, 12, 31),  # Approximate; real date unknown
                foreign_comp=not data['is_us'],
                brought_pts=data['brought_pts'],
                released=True,
                notes='Seeded from legacy _finals.html — first/last day are approximate.',
            ))
        Competition.objects.bulk_create(comp_objs, ignore_conflicts=True, batch_size=500)
        self.stdout.write(self.style.SUCCESS(f'  inserted {len(comp_objs)} competitions'))

        # --- Insert pilots
        pilot_objs = []
        for legacy_id, name in all_pilots.items():
            first, last = _split_name(name)
            pilot_objs.append(Pilot(
                id=legacy_id, hgclass=cls,
                first_name=first, last_name=last,
                search_term=name.lower(),
            ))
        Pilot.objects.bulk_create(pilot_objs, ignore_conflicts=True, batch_size=500)
        self.stdout.write(self.style.SUCCESS(f'  inserted {len(pilot_objs)} pilots'))

        # --- Insert rankings (one snapshot per year, dated Dec 31)
        ranking_objs = []
        comp_ids = set(all_comps.keys())
        for year, rankings in per_year_rankings:
            rdate = date(year, 12, 31)
            for r in rankings:
                kwargs = {
                    'hgclass': cls,
                    'rank_date': rdate,
                    'pilot_id': r.pilot_id,
                    'rank': r.rank,
                    'points': r.total_pts,
                }
                for slot in range(4):
                    if slot < len(r.top_four):
                        tf = r.top_four[slot]
                        if tf.comp_id in comp_ids:
                            kwargs[f'comp{slot+1}_id'] = tf.comp_id
                            kwargs[f'comp{slot+1}_pts'] = tf.pts
                ranking_objs.append(PilotRanking(**kwargs))
        PilotRanking.objects.bulk_create(ranking_objs, batch_size=1000)
        self.stdout.write(self.style.SUCCESS(f'  inserted {len(ranking_objs)} ranking rows'))

        # Reset PK sequences so future inserts don't collide
        from django.db import connection
        with connection.cursor() as cur:
            for tbl in ('pilots', 'competitions', 'pilot_rankings'):
                cur.execute(
                    f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), "
                    f"COALESCE((SELECT MAX(id) FROM {tbl}), 1));"
                )
        self.stdout.write(self.style.SUCCESS('Seed complete.'))
