from datetime import date

from django.db.models import Max, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from rest_framework import generics, views
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.response import Response

from ntss.core.models import (
    Competition, GliderClass, Pilot, PilotRanking, Result,
)

from .serializers import (
    CompetitionListSerializer,
    CompetitionDetailSerializer,
    PilotDetailSerializer,
    PilotListSerializer,
    PilotRankingSerializer,
)


def _hgclass(request) -> int:
    """Read ?class=N from query string; default to paragliding."""
    raw = request.query_params.get('class') or request.query_params.get('hgclass')
    if raw is None:
        return GliderClass.PARAGLIDING
    try:
        v = int(raw)
        if v in GliderClass.values:
            return v
    except (TypeError, ValueError):
        pass
    return GliderClass.PARAGLIDING


class RankingsList(views.APIView):
    """
    GET /api/public/rankings/?class=3&date=2014-12-31

    If `date` is omitted, returns the most recent rank_date for the class.
    The response includes the snapshot date used and the ranking rows.
    """
    def get(self, request):
        cls = _hgclass(request)
        raw_date = request.query_params.get('date')
        qs = PilotRanking.objects.filter(hgclass=cls)

        if raw_date:
            try:
                snap = date.fromisoformat(raw_date)
            except ValueError:
                return Response({'error': 'invalid date; use YYYY-MM-DD'}, status=400)
        else:
            snap = qs.aggregate(latest=Max('rank_date'))['latest']
            if snap is None:
                return Response({'rank_date': None, 'class': cls, 'rankings': [], 'available_dates': []})

        rows = (qs.filter(rank_date=snap)
                  .select_related('pilot', 'comp1', 'comp2', 'comp3', 'comp4')
                  .order_by('rank', 'pilot__last_name'))
        ser = PilotRankingSerializer(rows, many=True)

        # Surface all available snapshot dates for a date-picker on the frontend
        all_dates = list(
            PilotRanking.objects.filter(hgclass=cls)
                                .values_list('rank_date', flat=True)
                                .distinct()
                                .order_by('-rank_date')
        )
        return Response({
            'rank_date': snap,
            'class': cls,
            'rankings': ser.data,
            'available_dates': all_dates,
        })


class PilotDetail(views.APIView):
    """
    GET /api/public/pilots/:id/  -> pilot info + their ranking history (all snapshots).
    """
    def get(self, request, pilot_id: int):
        pilot = get_object_or_404(Pilot, pk=pilot_id)
        history = (PilotRanking.objects
                   .filter(pilot=pilot)
                   .select_related('comp1', 'comp2', 'comp3', 'comp4')
                   .order_by('-rank_date'))
        return Response({
            'pilot': PilotDetailSerializer(pilot).data,
            'history': PilotRankingSerializer(history, many=True).data,
        })


class CompetitionDetail(views.APIView):
    """
    GET /api/public/competitions/:id/ -> competition + per-pilot results, if any.
    """
    def get(self, request, comp_id: int):
        comp = get_object_or_404(Competition, pk=comp_id)
        # Per-pilot results (may be empty for seeded historical comps)
        results = (Result.objects.filter(competition=comp)
                   .select_related('pilot')
                   .order_by('position'))
        results_data = [{
            'position': r.position, 'score': r.score, 'ntss_pts': r.ntss_pts,
            'pilot_id': r.pilot_id,
            'pilot_name': f'{r.pilot.first_name} {r.pilot.last_name}'.strip(),
        } for r in results]
        return Response({
            'competition': CompetitionDetailSerializer(comp).data,
            'results': results_data,
        })


class CompetitionList(generics.ListAPIView):
    """
    GET /api/public/competitions/?class=3
    """
    serializer_class = CompetitionListSerializer

    def get_queryset(self):
        cls = _hgclass(self.request)
        return Competition.objects.filter(hgclass=cls, released=True).order_by('-last_day')


class PilotsListPagination(LimitOffsetPagination):
    default_limit = 50
    max_limit = 200


class PilotsList(generics.ListAPIView):
    """
    GET /api/public/pilots/?class=3&q=cohn
    Alphabetical pilot directory with prefix-search across last_name,
    first_name, civl_id. Paginates 50 at a time.
    """
    serializer_class = PilotListSerializer
    pagination_class = PilotsListPagination

    def get_queryset(self):
        cls = _hgclass(self.request)

        # Latest snapshot for this class (a single date) — fed into the
        # per-pilot rank subquery so we annotate each Pilot with their rank
        # on that date, falling back to NULL for pilots with no snapshot.
        latest_date = (
            PilotRanking.objects.filter(hgclass=cls)
            .aggregate(d=Max('rank_date'))['d']
        )
        rank_sq = (
            PilotRanking.objects
            .filter(hgclass=cls, pilot=OuterRef('pk'), rank_date=latest_date)
            .values('rank')[:1]
        )
        pts_sq = (
            PilotRanking.objects
            .filter(hgclass=cls, pilot=OuterRef('pk'), rank_date=latest_date)
            .values('points')[:1]
        )
        qs = (
            Pilot.objects.filter(hgclass=cls)
            .annotate(current_rank=Subquery(rank_sq))
            .annotate(current_points=Subquery(pts_sq))
        )
        q = (self.request.query_params.get('q') or '').strip()
        if q:
            cond = Q(last_name__istartswith=q) | Q(first_name__istartswith=q)
            if q.isdigit():
                cond |= Q(civl_id=int(q))
            qs = qs.filter(cond)
        return qs.order_by('last_name', 'first_name')
