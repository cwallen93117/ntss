"""
Scrape ntss.ushpa.aero (the live legacy site) into our DB.

What it does, per glider class (1, 3, 5):
  1. Walk historical snapshots — for every (year, month) requested, POST to
     /ntss<class>/index.php and parse rankings + competition list.
  2. Persist Pilot rows (legacy ID preserved), Competition rows, and one
     PilotRanking snapshot per (class, snapshot_date, pilot).
  3. For each unique competition encountered, POST to competition.php and
     persist Result rows (one per US pilot result).

Usage:
    # Just the current month, all 3 classes
    python manage.py scrape_live

    # Specific class + month
    python manage.py scrape_live --class 3 --year 2026 --month 5

    # Full historical sweep (December snapshots from 2014 forward + current)
    python manage.py scrape_live --history

    # Skip per-comp result fetching (faster but missing per-pilot results)
    python manage.py scrape_live --no-comps

    # Dry run — fetch + parse, no DB writes
    python manage.py scrape_live --dry-run

The scraper is polite: 0.6s default between requests, single-host connection
pooling via requests.Session. The whole run is wrapped in a transaction per
snapshot so a partial failure doesn't leave half-written PilotRanking sets.
"""
from __future__ import annotations

from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from ntss.core.models import (
    AuditLog, Competition, GliderClass, Participant, Pilot, PilotRanking, Result,
)
from ntss.legacy.live_scraper import LiveScraper, LiveIndexPage, parse_pilot_history


def _split_name(name: str) -> tuple[str, str]:
    parts = (name or '').strip().split()
    if not parts:
        return ('', '')
    if len(parts) == 1:
        return ('', parts[0])
    return (' '.join(parts[:-1]), parts[-1])


class Command(BaseCommand):
    help = 'Scrape ntss.ushpa.aero into the local DB.'

    def add_arguments(self, parser):
        parser.add_argument('--class', dest='hgclass', type=int, choices=[1, 3, 5],
                            help='Single class (default: all of 1, 3, 5)')
        parser.add_argument('--year',  type=int)
        parser.add_argument('--month', type=int, choices=range(1, 13))
        parser.add_argument('--history', action='store_true',
                            help='Walk Dec snapshots from --start-year forward')
        parser.add_argument('--start-year', type=int, default=2014)
        parser.add_argument('--no-comps', action='store_true',
                            help='Skip competition.php fetch (no per-pilot Result rows)')
        parser.add_argument('--include-pilots', action='store_true',
                            help='After comp scrape, also fetch each pilot.php for full '
                                 'comp history (back-fills Result rows for older comps).')
        parser.add_argument('--delay', type=float, default=0.6,
                            help='Seconds between HTTP requests (default 0.6)')
        parser.add_argument('--max-comps', type=int, default=None,
                            help='Cap how many comps to fetch per run (debug)')
        parser.add_argument('--max-pilots', type=int, default=None,
                            help='Cap pilot.php fetches per class when --include-pilots is set')
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--base-url', default='https://ntss.ushpa.aero')

    def handle(self, *args, **opts):
        scraper = LiveScraper(base_url=opts['base_url'], delay_seconds=opts['delay'])

        classes = [opts['hgclass']] if opts['hgclass'] else [1, 3, 5]

        # Build the (class, year, month) work list
        jobs: list[tuple[int, int, int]] = []
        today = timezone.now().date()
        if opts['year'] and opts['month']:
            for c in classes:
                jobs.append((c, opts['year'], opts['month']))
        elif opts['history']:
            for c in classes:
                for y in range(opts['start_year'], today.year):
                    jobs.append((c, y, 12))
                jobs.append((c, today.year, today.month))
        else:
            for c in classes:
                jobs.append((c, today.year, today.month))

        comp_ids_seen: set[tuple[int, int]] = set()  # (hgclass, comp_id)
        stats = {'snapshots': 0, 'pilots_seen': set(),
                 'comps_seen': set(), 'rankings_written': 0,
                 'comp_pages_fetched': 0, 'results_written': 0}

        # === Phase 1: index pages ===
        for hgclass, year, month in jobs:
            self.stdout.write(self.style.HTTP_INFO(
                f'Index → ntss{hgclass}/index.php  {year}-{month:02d}'
            ))
            try:
                page = scraper.fetch_index(hgclass, year, month)
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'  failed: {e}'))
                continue
            self._persist_index(page, opts, stats)
            stats['snapshots'] += 1
            for c in page.competitions:
                comp_ids_seen.add((hgclass, c.legacy_id))
            for r in page.rankings:
                for tf in r.top_four:
                    comp_ids_seen.add((hgclass, tf.comp_id))

        # === Phase 2: comp pages (per-pilot results) ===
        if not opts['no_comps']:
            comp_list = list(comp_ids_seen)
            if opts['max_comps']:
                comp_list = comp_list[: opts['max_comps']]
            for i, (hgclass, cid) in enumerate(comp_list, 1):
                self.stdout.write(
                    f'  Comp [{i}/{len(comp_list)}] ntss{hgclass}/competition.php?id={cid}'
                )
                try:
                    detail = scraper.fetch_competition(hgclass, cid)
                except Exception as e:
                    self.stdout.write(self.style.WARNING(f'    skip: {e}'))
                    continue
                stats['comp_pages_fetched'] += 1
                self._persist_comp_detail(hgclass, detail, opts, stats)

        # === Phase 3: pilot histories (optional) ===
        if opts.get('include_pilots'):
            self._scrape_pilot_histories(scraper, opts, stats)

        # === Summary ===
        if not opts['dry_run']:
            AuditLog.objects.create(
                actor='system',
                action='scrape_live',
                detail={
                    'snapshots': stats['snapshots'],
                    'comp_pages_fetched': stats['comp_pages_fetched'],
                    'rankings_written': stats['rankings_written'],
                    'results_written': stats['results_written'],
                    'unique_pilots': len(stats['pilots_seen']),
                    'unique_comps': len(stats['comps_seen']),
                    'classes': classes,
                },
            )
        for k in ('snapshots', 'comp_pages_fetched', 'rankings_written', 'results_written'):
            self.stdout.write(f'  {k}: {stats[k]}')
        self.stdout.write(f'  unique pilots: {len(stats["pilots_seen"])}')
        self.stdout.write(f'  unique comps:  {len(stats["comps_seen"])}')
        self.stdout.write(self.style.SUCCESS('Done.'))

    # -----------------------------------------------------------------

    def _persist_index(self, page: LiveIndexPage, opts: dict, stats: dict) -> None:
        if opts['dry_run']:
            self.stdout.write(
                f'    parsed {len(page.rankings)} pilots, '
                f'{len(page.competitions)} comps in window'
            )
            stats['rankings_written'] += len(page.rankings)
            return

        with transaction.atomic():
            # Upsert competitions
            for c in page.competitions:
                Competition.objects.update_or_create(
                    pk=c.legacy_id,
                    defaults={
                        'hgclass': page.hgclass,
                        'title': c.title,
                        'brought_pts': c.brought_pts,
                        'foreign_comp': not c.is_us,
                        'released': True,
                        # First/last day are unknown from the index page —
                        # use Jan 1 / Dec 31 of the column year as placeholders
                        'first_day': date(c.year_column or page.snapshot_date.year, 1, 1),
                        'last_day':  date(c.year_column or page.snapshot_date.year, 12, 31),
                    },
                )
                stats['comps_seen'].add(c.legacy_id)

            # Upsert pilots
            for r in page.rankings:
                first, last = _split_name(r.name)
                Pilot.objects.update_or_create(
                    pk=r.pilot_id,
                    defaults={
                        'hgclass': page.hgclass,
                        'first_name': first, 'last_name': last,
                        'search_term': r.name.lower(),
                    },
                )
                stats['pilots_seen'].add(r.pilot_id)

            # Replace this snapshot's ranking rows in one shot
            PilotRanking.objects.filter(
                hgclass=page.hgclass, rank_date=page.snapshot_date,
            ).delete()
            pr_objs = []
            for r in page.rankings:
                kwargs: dict = {
                    'hgclass': page.hgclass,
                    'rank_date': page.snapshot_date,
                    'pilot_id': r.pilot_id,
                    'rank': r.rank,
                    'points': r.points,
                }
                for slot, tf in enumerate(r.top_four[:4]):
                    kwargs[f'comp{slot+1}_id'] = tf.comp_id
                    kwargs[f'comp{slot+1}_pts'] = tf.pts
                pr_objs.append(PilotRanking(**kwargs))
            PilotRanking.objects.bulk_create(pr_objs, batch_size=500)
            stats['rankings_written'] += len(pr_objs)

            self.stdout.write(
                self.style.SUCCESS(
                    f'    {page.snapshot_date}  '
                    f'{len(page.rankings)} ranked, '
                    f'{len(page.competitions)} comps in window'
                )
            )
        self._reset_pk_sequences()

    def _persist_comp_detail(self, hgclass: int, detail, opts: dict, stats: dict) -> None:
        if opts['dry_run']:
            stats['results_written'] += len(detail.us_results)
            return
        with transaction.atomic():
            updates: dict = {}
            if detail.first_day:    updates['first_day'] = detail.first_day
            if detail.last_day:     updates['last_day']  = detail.last_day
            if detail.brought_pts:  updates['brought_pts'] = detail.brought_pts
            if detail.winner_score: updates['winner_score'] = detail.winner_score
            if detail.sum_task_win: updates['sum_task_win'] = detail.sum_task_win
            if detail.foreign_comp is not None:
                updates['foreign_comp'] = detail.foreign_comp
            if detail.title:        updates['title'] = detail.title
            if updates:
                Competition.objects.filter(pk=detail.legacy_id).update(**updates)

            # Replace per-comp results. Comp results table shows plain pilot
            # names — no IDs — so we name-match against existing Pilot rows
            # from the index scrape, creating fresh rows for any unranked
            # pilots that only appear here.
            Result.objects.filter(competition_id=detail.legacy_id).delete()
            for r in detail.us_results:
                first, last = _split_name(r.pilot_name)
                pilot_id = r.pilot_id
                if pilot_id:
                    Pilot.objects.update_or_create(
                        pk=pilot_id,
                        defaults={
                            'hgclass': hgclass,
                            'first_name': first, 'last_name': last,
                            'search_term': r.pilot_name.lower(),
                        },
                    )
                else:
                    match = Pilot.objects.filter(
                        hgclass=hgclass,
                        first_name__iexact=first,
                        last_name__iexact=last,
                    ).first()
                    if match:
                        pilot_id = match.id
                    else:
                        new_pilot = Pilot.objects.create(
                            hgclass=hgclass,
                            first_name=first, last_name=last,
                            search_term=r.pilot_name.lower(),
                        )
                        pilot_id = new_pilot.id
                stats['pilots_seen'].add(pilot_id)
                Result.objects.create(
                    hgclass=hgclass,
                    competition_id=detail.legacy_id,
                    pilot_id=pilot_id,
                    position=r.position,
                    score=r.score,
                    ntss_pts=r.ntss_pts,
                )
                stats['results_written'] += 1

            # Persist foreign participants — replace this comp's foreign rows
            Participant.objects.filter(
                competition_id=detail.legacy_id, pilot__isnull=True,
            ).delete()
            if detail.foreign_participants:
                Participant.objects.bulk_create([
                    Participant(
                        competition_id=detail.legacy_id,
                        pilot=None,
                        civl_id=fp.civl_id,
                        civl_name=fp.civl_name[:128],
                        points=fp.points,
                    ) for fp in detail.foreign_participants
                ])
                stats['foreign_written'] = stats.get('foreign_written', 0) + len(detail.foreign_participants)
        self._reset_pk_sequences()

    def _scrape_pilot_histories(self, scraper: LiveScraper, opts: dict, stats: dict) -> None:
        """
        For every pilot in the DB with a known legacy ID (created from index
        scrape), fetch /ntss<class>/pilot.php?id=N and parse the comp-history
        table. Each row is a (comp_name, date, position, score, ntss_pts)
        record we can resolve to an existing Competition (by name within
        class) and turn into a Result row.
        """
        max_per_run = opts.get('max_pilots') or 99999
        for cls in [opts['hgclass']] if opts['hgclass'] else [1, 3, 5]:
            pilots = list(
                Pilot.objects.filter(hgclass=cls)
                             .order_by('id')
                             .values_list('id', 'first_name', 'last_name')[:max_per_run]
            )
            self.stdout.write(self.style.HTTP_INFO(
                f'\n=== Pilot history scrape: class {cls}, {len(pilots)} pilots ==='
            ))
            for i, (pid, first, last) in enumerate(pilots, 1):
                self.stdout.write(
                    f'  [{i}/{len(pilots)}] pilot.php?id={pid}  ({first} {last})'
                )
                try:
                    html = scraper.fetch_pilot_html(cls, pid)
                except Exception as e:
                    self.stdout.write(self.style.WARNING(f'    skip: {e}'))
                    continue
                history = parse_pilot_history(html)
                if not history:
                    continue
                self._persist_pilot_history(cls, pid, history, opts, stats)

    def _persist_pilot_history(self, hgclass: int, pilot_id: int, history, opts: dict, stats: dict) -> None:
        if opts['dry_run']:
            stats['history_rows_seen'] = stats.get('history_rows_seen', 0) + len(history)
            return
        with transaction.atomic():
            for h in history:
                # Resolve competition by exact title within the same class.
                comp = Competition.objects.filter(
                    hgclass=hgclass, title__iexact=h.comp_title,
                ).first()
                if not comp:
                    # Create a placeholder comp shell — we know the date and
                    # title, that's enough to anchor a Result row.
                    comp = Competition.objects.create(
                        hgclass=hgclass, title=h.comp_title,
                        first_day=h.comp_date, last_day=h.comp_date,
                        released=True,
                    )
                    stats['comps_seen'].add(comp.id)
                # Skip if we already have a Result for this (pilot, comp)
                if Result.objects.filter(competition=comp, pilot_id=pilot_id).exists():
                    continue
                Result.objects.create(
                    hgclass=hgclass, competition=comp, pilot_id=pilot_id,
                    position=h.position, score=h.score, ntss_pts=h.ntss_pts,
                )
                stats['history_results_added'] = stats.get('history_results_added', 0) + 1
        self._reset_pk_sequences()

    def _reset_pk_sequences(self) -> None:
        from django.db import connection
        with connection.cursor() as cur:
            for tbl in ('pilots', 'competitions', 'pilot_rankings', 'results'):
                cur.execute(
                    f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), "
                    f"GREATEST(COALESCE((SELECT MAX(id) FROM {tbl}), 1), 1));"
                )
