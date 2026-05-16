from django.db import connection
from django.http import JsonResponse


def health(request):
    db_ok = False
    try:
        with connection.cursor() as cur:
            cur.execute('SELECT 1')
            db_ok = cur.fetchone()[0] == 1
    except Exception:
        db_ok = False
    return JsonResponse({
        'status': 'ok' if db_ok else 'degraded',
        'service': 'ntss-api',
        'db': db_ok,
    })
