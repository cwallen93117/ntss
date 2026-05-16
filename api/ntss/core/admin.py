"""
Django admin registration. This is the editor surface that replaces the
legacy editcompetition.php / editpilot.php / editresults.php / editparticipants.php
PHP screens. Most of the admin UX comes free from Django's ModelAdmin.
"""
from django.contrib import admin

from . import models

# Re-brand the Django admin to "Administration" — drop the Django prefix
# and theme to match the main NTSS site (cobalt + red + Montserrat).
admin.site.site_header = 'Administration'
admin.site.site_title = 'NTSS Administration'
admin.site.index_title = 'Administration'


@admin.register(models.Global)
class GlobalAdmin(admin.ModelAdmin):
    list_display = ('hgclass', 'field', 'value')
    list_filter = ('hgclass',)
    search_fields = ('field', 'value')


@admin.register(models.Pilot)
class PilotAdmin(admin.ModelAdmin):
    list_display = ('id', 'last_name', 'first_name', 'hgclass', 'civl_id', 'points')
    list_filter = ('hgclass',)
    search_fields = ('last_name', 'first_name', 'civl_id', 'search_term')
    ordering = ('last_name', 'first_name')
    readonly_fields = (
        'comp1', 'comp1_pts', 'comp2', 'comp2_pts',
        'comp3', 'comp3_pts', 'comp4', 'comp4_pts', 'points',
    )


@admin.register(models.UsPointsPilot)
class UsPointsPilotAdmin(admin.ModelAdmin):
    list_display = ('id', 'last_name', 'first_name', 'hgclass', 'year', 'bring')
    list_filter = ('hgclass', 'year')
    search_fields = ('last_name', 'first_name')


class ResultInline(admin.TabularInline):
    model = models.Result
    extra = 0
    fields = ('position', 'pilot', 'score', 'ntss_pts')
    readonly_fields = ('ntss_pts',)
    autocomplete_fields = ('pilot',)


class ParticipantInline(admin.TabularInline):
    model = models.Participant
    extra = 0
    fields = ('pilot', 'civl_id', 'civl_name', 'points')
    autocomplete_fields = ('pilot',)


@admin.register(models.Competition)
class CompetitionAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'hgclass', 'first_day', 'last_day', 'foreign_comp', 'released', 'brought_pts')
    list_filter = ('hgclass', 'released', 'foreign_comp')
    search_fields = ('title',)
    date_hierarchy = 'last_day'
    readonly_fields = ('brought_pts', 'ntss_pilots', 'pilots', 'created_at', 'updated_at')
    inlines = (ResultInline, ParticipantInline)
    fieldsets = (
        (None, {'fields': ('hgclass', 'title', 'first_day', 'last_day', 'foreign_comp', 'civl_id')}),
        ('Scoring', {'fields': ('sum_task_win', 'winner_score')}),
        ('Status', {'fields': ('released', 'notes')}),
        ('Computed (recalc-managed)', {
            'fields': ('brought_pts', 'pilots', 'ntss_pilots', 'created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )


@admin.register(models.Result)
class ResultAdmin(admin.ModelAdmin):
    list_display = ('id', 'competition', 'pilot', 'position', 'score', 'ntss_pts')
    list_filter = ('hgclass',)
    search_fields = ('competition__title', 'pilot__last_name', 'pilot__first_name')
    autocomplete_fields = ('competition', 'pilot')
    readonly_fields = ('ntss_pts',)


@admin.register(models.Participant)
class ParticipantAdmin(admin.ModelAdmin):
    list_display = ('id', 'competition', 'pilot', 'civl_name', 'civl_id', 'points')
    search_fields = ('competition__title', 'pilot__last_name', 'civl_name')
    autocomplete_fields = ('competition', 'pilot')


@admin.register(models.PilotRanking)
class PilotRankingAdmin(admin.ModelAdmin):
    list_display = ('id', 'rank_date', 'rank', 'pilot', 'points', 'hgclass')
    list_filter = ('hgclass', 'rank_date')
    search_fields = ('pilot__last_name', 'pilot__first_name')
    autocomplete_fields = ('pilot', 'comp1', 'comp2', 'comp3', 'comp4')
    date_hierarchy = 'rank_date'
    ordering = ('-rank_date', 'rank')


@admin.register(models.Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'organizer_verified', 'hgclass')
    list_filter = ('role', 'organizer_verified', 'hgclass')
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name')
    autocomplete_fields = ('user',)


@admin.register(models.AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'actor', 'action', 'target_type', 'target_id', 'hgclass')
    list_filter = ('action', 'hgclass')
    search_fields = ('actor', 'action', 'target_id')
    date_hierarchy = 'timestamp'
    readonly_fields = ('timestamp', 'actor', 'hgclass', 'action', 'target_type', 'target_id', 'detail')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
