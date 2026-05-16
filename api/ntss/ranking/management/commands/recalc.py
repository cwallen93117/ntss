"""
Manually trigger a ranking recalc.

Usage:
    python manage.py recalc --start 2026-01-01
    python manage.py recalc --start 2026-01-01 --end 2026-06-01
    python manage.py recalc --start 2026-01-01 --hgclass 3
    python manage.py recalc --comp 158       # recompute from this comp's month forward
"""
from datetime import date

from django.core.management.base import BaseCommand, CommandError

from ntss.core.models import Competition, GliderClass
from ntss.ranking.services import recalc, recalc_for_competition


class Command(BaseCommand):
    help = 'Recompute pilot rankings + competition points across a date range.'

    def add_arguments(self, parser):
        parser.add_argument('--start', help='YYYY-MM-DD (inclusive, normalized to first-of-month)')
        parser.add_argument('--end',   help='YYYY-MM-DD (inclusive, default: this month)')
        parser.add_argument('--hgclass', type=int, default=GliderClass.PARAGLIDING)
        parser.add_argument('--comp', type=int, help='Competition ID; recompute from comp.last_day forward')

    def handle(self, *args, **opts):
        if opts['comp']:
            comp = Competition.objects.filter(pk=opts['comp']).first()
            if not comp:
                raise CommandError(f'Competition {opts["comp"]} not found')
            self.stdout.write(self.style.HTTP_INFO(
                f'Recalc from {comp.title} (last_day={comp.last_day}) forward...'
            ))
            stats = recalc_for_competition(comp)
        else:
            if not opts['start']:
                raise CommandError('Must pass --start YYYY-MM-DD or --comp <id>')
            try:
                start = date.fromisoformat(opts['start'])
                end = date.fromisoformat(opts['end']) if opts['end'] else None
            except ValueError as e:
                raise CommandError(f'Bad date: {e}')
            self.stdout.write(self.style.HTTP_INFO(
                f'Recalc class={opts["hgclass"]} from {start} to {end or "today"}...'
            ))
            stats = recalc(opts['hgclass'], start, end)

        for k, v in stats.items():
            self.stdout.write(f'  {k}: {v}')
        self.stdout.write(self.style.SUCCESS('Done.'))
