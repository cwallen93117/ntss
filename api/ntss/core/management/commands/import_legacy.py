"""
Import a legacy NTSS XML export (produced by the PHP `exportalldbtables.php`)
into the modern Django schema.

Usage:
    python manage.py import_legacy /path/to/ntss_export.xml [--wipe]

The exporter writes one <table> element per legacy table, with one <row>
per record and one <column> child per field. We map columns 1:1 to model
fields (with snake_case rename) and skip the `password` column on
ntssusers — MD5 hashes don't migrate; admins reset via email.

This command is idempotent only with --wipe (clears existing rows in the
target tables first). Without --wipe, repeated imports will conflict.

The command is written to be safe to commit even before we have a real
export: it short-circuits on missing input file and the table-mapping
dict is the source-of-truth for the legacy → modern column rename.
"""
from __future__ import annotations

import sys
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


# Map legacy table name -> (Django model class, {legacy_col -> model_field})
# Filled lazily in handle() to avoid AppRegistryNotReady at import time.
def _table_map():
    from ntss.core import models as m
    return {
        'globals': (m.Global, {
            'class': 'hgclass', 'field': 'field', 'value': 'value',
        }),
        'pilots': (m.Pilot, {
            'id': 'id', 'class': 'hgclass', 'civlId': 'civl_id',
            'searchTerm': 'search_term', 'lastName': 'last_name', 'firstName': 'first_name',
            'points': 'points',
            'comp1Id': 'comp1_id', 'comp1Pts': 'comp1_pts',
            'comp2Id': 'comp2_id', 'comp2Pts': 'comp2_pts',
            'comp3Id': 'comp3_id', 'comp3Pts': 'comp3_pts',
            'comp4Id': 'comp4_id', 'comp4Pts': 'comp4_pts',
        }),
        'usPointsPilots': (m.UsPointsPilot, {
            'id': 'id', 'class': 'hgclass', 'year': 'year', 'civlId': 'civl_id',
            'lastName': 'last_name', 'firstName': 'first_name', 'bring': 'bring',
        }),
        'competitions': (m.Competition, {
            'id': 'id', 'class': 'hgclass', 'title': 'title',
            'released': 'released',
            'firstDay': 'first_day', 'lastDay': 'last_day',
            'foreignComp': 'foreign_comp', 'civlId': 'civl_id',
            'broughtPts': 'brought_pts', 'sumTaskWin': 'sum_task_win',
            'winnerScore': 'winner_score', 'pilots': 'pilots',
            'ntssPilots': 'ntss_pilots', 'notes': 'notes',
        }),
        'results': (m.Result, {
            'id': 'id', 'class': 'hgclass',
            'competitionId': 'competition_id', 'pilotId': 'pilot_id',
            'position': 'position', 'score': 'score', 'ntssPts': 'ntss_pts',
        }),
        'participants': (m.Participant, {
            'id': 'id', 'competitionId': 'competition_id',
            'ntssId': 'pilot_id',  # Legacy: ntssId=0 means foreign; we'll null it below
            'civlId': 'civl_id', 'civlName': 'civl_name', 'points': 'points',
        }),
        'pilotrankings': (m.PilotRanking, {
            'id': 'id', 'class': 'hgclass', 'rankDate': 'rank_date',
            'pilotId': 'pilot_id', 'rank': 'rank', 'points': 'points',
            'comp1Id': 'comp1_id', 'comp1Pts': 'comp1_pts',
            'comp2Id': 'comp2_id', 'comp2Pts': 'comp2_pts',
            'comp3Id': 'comp3_id', 'comp3Pts': 'comp3_pts',
            'comp4Id': 'comp4_id', 'comp4Pts': 'comp4_pts',
        }),
        # ntssusers — intentionally NOT migrated (MD5 hashes are useless and
        # we want admins to set new Argon2 passwords via password-reset email).
    }


class Command(BaseCommand):
    help = 'Import a legacy NTSS XML export into the modern schema.'

    def add_arguments(self, parser):
        parser.add_argument('xml_path', type=str, help='Path to the XML file produced by exportalldbtables.php')
        parser.add_argument('--wipe', action='store_true',
                            help='Truncate target tables before importing (otherwise conflicts on PK collide).')
        parser.add_argument('--dry-run', action='store_true',
                            help='Parse and report counts; do not write anything.')

    def handle(self, *args, **opts):
        xml_path = Path(opts['xml_path'])
        if not xml_path.exists():
            raise CommandError(f'XML file not found: {xml_path}')

        try:
            from lxml import etree
        except ImportError:
            raise CommandError('lxml is required: pip install lxml')

        table_map = _table_map()
        self.stdout.write(self.style.HTTP_INFO(f'Parsing {xml_path}...'))

        # Stream-parse to avoid loading the entire DB into memory
        counts: dict[str, int] = {}
        per_table_rows: dict[str, list[dict]] = {}
        for event, elem in etree.iterparse(str(xml_path), events=('end',), tag='table'):
            tname = elem.get('name')
            if tname not in table_map:
                self.stdout.write(self.style.WARNING(f'  skipping unknown table {tname}'))
                elem.clear()
                continue
            rows = []
            for row in elem.findall('row'):
                rec = {}
                for col in row.findall('column'):
                    rec[col.get('name')] = col.text
                rows.append(rec)
            counts[tname] = len(rows)
            per_table_rows[tname] = rows
            self.stdout.write(f'  {tname}: {len(rows)} rows')
            elem.clear()

        if opts['dry_run']:
            self.stdout.write(self.style.SUCCESS('Dry run — no DB writes.'))
            return

        # Insert in an order that respects FK dependencies
        order = ['globals', 'pilots', 'usPointsPilots', 'competitions',
                 'results', 'participants', 'pilotrankings']

        with transaction.atomic():
            if opts['wipe']:
                self.stdout.write(self.style.WARNING('Wiping target tables...'))
                for tname in reversed(order):
                    if tname in table_map:
                        Model, _ = table_map[tname]
                        Model.objects.all().delete()

            for tname in order:
                if tname not in per_table_rows:
                    continue
                Model, col_map = table_map[tname]
                rows = per_table_rows[tname]
                objects = []
                for raw in rows:
                    kwargs = {}
                    for legacy_col, model_field in col_map.items():
                        v = raw.get(legacy_col)
                        if v is None or v == '':
                            continue
                        # Special-case: participants.ntssId == 0 means foreign — null pilot_id
                        if tname == 'participants' and legacy_col == 'ntssId' and v == '0':
                            continue
                        # Booleans: legacy uses 0/1 strings
                        if model_field in ('foreign_comp', 'released'):
                            kwargs[model_field] = (v == '1')
                            continue
                        kwargs[model_field] = v
                    objects.append(Model(**kwargs))
                Model.objects.bulk_create(objects, batch_size=1000)
                self.stdout.write(self.style.SUCCESS(f'  inserted {len(objects)} into {Model.__name__}'))

        self.stdout.write(self.style.SUCCESS('Import complete.'))
        # Reset PK sequences so subsequent inserts don't collide with imported IDs
        self._fix_sequences()

    def _fix_sequences(self):
        """
        Reset Postgres sequences to MAX(id)+1 for tables we wrote with explicit IDs.
        Otherwise the next insert tries to reuse an ID and PK-conflicts.
        """
        from django.db import connection
        from ntss.core import models as m
        targets = [m.Global, m.Pilot, m.UsPointsPilot, m.Competition, m.Result,
                   m.Participant, m.PilotRanking]
        with connection.cursor() as cur:
            for Model in targets:
                table = Model._meta.db_table
                cur.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                    f"COALESCE((SELECT MAX(id) FROM {table}), 1));"
                )
        self.stdout.write(self.style.HTTP_INFO('PK sequences reset.'))
