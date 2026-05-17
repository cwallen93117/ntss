from rest_framework import serializers

from ntss.core.models import Competition, Pilot, PilotRanking


class CompetitionListSerializer(serializers.ModelSerializer):
    """Minimal fields for list views."""
    class Meta:
        model = Competition
        fields = ('id', 'title', 'first_day', 'last_day', 'foreign_comp',
                  'brought_pts', 'hgclass', 'released')


class CompetitionDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = Competition
        fields = ('id', 'title', 'first_day', 'last_day', 'foreign_comp',
                  'brought_pts', 'sum_task_win', 'winner_score', 'pilots',
                  'ntss_pilots', 'notes', 'hgclass', 'released')


class PilotListSerializer(serializers.ModelSerializer):
    current_rank = serializers.IntegerField(read_only=True, allow_null=True)
    current_points = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = Pilot
        fields = ('id', 'first_name', 'last_name', 'civl_id', 'hgclass',
                  'is_foreign', 'current_rank', 'current_points')


class PilotDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pilot
        fields = ('id', 'first_name', 'last_name', 'civl_id', 'hgclass', 'points')


class TopFourCompSerializer(serializers.Serializer):
    """Inline summary of a comp slot in a ranking row."""
    comp_id = serializers.IntegerField()
    title = serializers.CharField()
    pts = serializers.IntegerField()


class PilotRankingSerializer(serializers.ModelSerializer):
    pilot_name = serializers.SerializerMethodField()
    top_four = serializers.SerializerMethodField()

    class Meta:
        model = PilotRanking
        fields = ('id', 'rank_date', 'rank', 'points', 'pilot', 'pilot_name',
                  'top_four', 'hgclass')

    def get_pilot_name(self, obj):
        return f'{obj.pilot.first_name} {obj.pilot.last_name}'.strip()

    def get_top_four(self, obj):
        out = []
        for slot in range(1, 5):
            cid = getattr(obj, f'comp{slot}_id')
            if not cid:
                continue
            comp = getattr(obj, f'comp{slot}')
            out.append({
                'comp_id': cid,
                'title': comp.title if comp else '',
                'pts': getattr(obj, f'comp{slot}_pts') or 0,
                'foreign_comp': bool(comp.foreign_comp) if comp else False,
            })
        return out
