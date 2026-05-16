from rest_framework import status, views
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from ntss.core.models import GliderClass
from ntss.parsers.csv_results import parse_results_csv
from ntss.parsers.civl_url import fetch_civl, CivlFetchError

from .models import Submission, SubmissionFormat, SubmissionState
from .permissions import IsAuthenticatedOrganizer


def _coerce_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _coerce_bool(v):
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in {'1', 'true', 'yes', 'on'}


class SubmitView(views.APIView):
    """
    POST /api/uploads/submit/

    Two flavors, distinguished by Content-Type:

    A) JSON (manual entry):
       {
         "title": "Rat Race Nationals 2026",
         "first_day": "2026-06-21", "last_day": "2026-06-27",
         "foreign_comp": false,
         "sum_task_win": 2820, "winner_score": 945,
         "civl_id": null,
         "hgclass": 3,
         "organizer_name": "Jane Doe", "organizer_email": "jane@example.com",
         "notes": "...",
         "results": [{"position": 1, "first_name": "Sam", "last_name": "Smith", "score": 945, "civl_id": 12345}, ...]
       }

    B) multipart/form-data (CSV upload):
       Same metadata fields plus a `csv_file` part. The CSV is parsed
       server-side; results in the body are ignored if csv_file is present.
    """
    parser_classes = (JSONParser, MultiPartParser, FormParser)
    permission_classes = (IsAuthenticatedOrganizer,)

    def post(self, request):
        d = request.data
        try:
            title = (d.get('title') or '').strip()
            first_day = d['first_day']
            last_day = d['last_day']
            if not title:
                raise KeyError('title')
        except KeyError as e:
            return Response({'error': f'missing required field: {e}'}, status=status.HTTP_400_BAD_REQUEST)

        hgclass = _coerce_int(d.get('hgclass'), GliderClass.PARAGLIDING)
        if hgclass not in GliderClass.values:
            return Response({'error': 'invalid hgclass'}, status=400)

        # CSV path
        upload = request.FILES.get('csv_file')
        results: list[dict] = []
        fmt = SubmissionFormat.MANUAL
        raw_filename = ''
        raw_content: bytes | None = None
        if upload:
            try:
                raw_content = upload.read()
                results = parse_results_csv(raw_content)
                fmt = SubmissionFormat.CSV
                raw_filename = upload.name
            except ValueError as e:
                return Response({'error': f'CSV parse failed: {e}'}, status=400)
        else:
            results = d.get('results') or []
            if not isinstance(results, list):
                return Response({'error': 'results must be a list'}, status=400)

        if not results:
            return Response({'error': 'no results provided'}, status=400)

        sub = Submission.objects.create(
            state=SubmissionState.PENDING,
            format=fmt,
            hgclass=hgclass,
            title=title,
            first_day=first_day,
            last_day=last_day,
            foreign_comp=_coerce_bool(d.get('foreign_comp', False)),
            civl_id=_coerce_int(d.get('civl_id'), 0) or None,
            sum_task_win=_coerce_int(d.get('sum_task_win')),
            winner_score=_coerce_int(d.get('winner_score')),
            notes=(d.get('notes') or '').strip(),
            organizer_name=(d.get('organizer_name') or '').strip(),
            organizer_email=(d.get('organizer_email') or '').strip(),
            payload={'results': results},
            raw_filename=raw_filename,
            raw_content=raw_content,
        )
        return Response({
            'id': sub.id,
            'state': sub.state,
            'num_results': sub.num_results,
            'message': 'Submission received. An admin will review it shortly.',
        }, status=status.HTTP_201_CREATED)


class CivlFetchPreviewView(views.APIView):
    """
    POST /api/uploads/civl-fetch/  body: {"url": "https://civlcomps.org/..."}

    Fetches the CIVL results page server-side and returns a preview of the
    parsed comp metadata + per-pilot rows. The organizer reviews + edits the
    preview, then POSTs to /api/uploads/submit/ to create a Submission.

    Organizer auth required (same gate as submit).
    """
    permission_classes = (IsAuthenticatedOrganizer,)

    def post(self, request):
        url = (request.data.get('url') or '').strip()
        if not url:
            return Response({'error': 'url is required'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            parsed = fetch_civl(url)
        except CivlFetchError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            'title': parsed.title,
            'civl_id': parsed.civl_id,
            'first_day': parsed.first_day,
            'last_day': parsed.last_day,
            'foreign_comp': parsed.foreign_comp,
            'winner_score': parsed.winner_score,
            'sum_task_win': parsed.sum_task_win,
            'num_tasks': parsed.num_tasks,
            'num_results': len(parsed.results),
            'results': parsed.results,
            'source_url': parsed.raw_url,
        })


class SubmissionStatusView(views.APIView):
    """
    GET /api/uploads/submissions/:id/  -> public status check (no PII).
    """
    permission_classes = (AllowAny,)

    def get(self, request, pk):
        sub = Submission.objects.filter(pk=pk).first()
        if not sub:
            return Response({'error': 'not found'}, status=404)
        return Response({
            'id': sub.id,
            'title': sub.title,
            'state': sub.state,
            'num_results': sub.num_results,
            'submitted_at': sub.submitted_at,
            'reviewed_at': sub.reviewed_at,
            'reject_reason': sub.reject_reason if sub.state == SubmissionState.REJECTED else '',
            'created_competition_id': sub.created_competition_id,
        })
