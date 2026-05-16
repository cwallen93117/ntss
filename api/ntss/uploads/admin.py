"""Admin queue for organizer-submitted competition results."""
from django.contrib import admin, messages
from django.utils.html import format_html

from .models import Submission, SubmissionState
from .services import approve_submission, reject_submission


@admin.action(description='Approve selected submissions (creates Competition + Results)')
def approve_action(modeladmin, request, queryset):
    ok, fail = 0, 0
    for sub in queryset:
        try:
            approve_submission(sub, reviewer=request.user.username or 'admin')
            ok += 1
        except Exception as e:  # noqa: BLE001
            fail += 1
            messages.error(request, f'#{sub.id} {sub.title}: {e}')
    if ok:
        messages.success(request, f'Approved {ok} submission(s).')
    if fail:
        messages.warning(request, f'{fail} failure(s) — see errors above.')


@admin.action(description='Reject selected submissions (set reject reason in change form first)')
def reject_action(modeladmin, request, queryset):
    n = 0
    for sub in queryset:
        try:
            reject_submission(sub, reviewer=request.user.username or 'admin',
                              reason=sub.reject_reason or 'No reason provided')
            n += 1
        except Exception as e:  # noqa: BLE001
            messages.error(request, f'#{sub.id}: {e}')
    if n:
        messages.success(request, f'Rejected {n} submission(s).')


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ('id', 'state', 'title', 'first_day', 'last_day',
                    'num_results', 'organizer_name', 'submitted_at', 'created_competition')
    list_filter = ('state', 'format', 'foreign_comp', 'hgclass')
    search_fields = ('title', 'organizer_name', 'organizer_email')
    date_hierarchy = 'submitted_at'
    readonly_fields = ('submitted_at', 'reviewed_at', 'reviewer',
                       'created_competition', 'payload_preview',
                       'num_results')
    actions = (approve_action, reject_action)

    fieldsets = (
        ('State', {'fields': ('state', 'reviewed_at', 'reviewer',
                              'created_competition', 'reject_reason')}),
        ('Competition', {'fields': ('hgclass', 'title', 'first_day', 'last_day',
                                    'foreign_comp', 'civl_id', 'sum_task_win',
                                    'winner_score', 'notes')}),
        ('Submitter', {'fields': ('organizer_name', 'organizer_email',
                                  'format', 'raw_filename', 'submitted_at')}),
        ('Results payload', {'fields': ('num_results', 'payload_preview', 'payload')}),
    )

    def payload_preview(self, obj):
        rows = (obj.payload or {}).get('results', []) or []
        if not rows:
            return '(no rows)'
        head = rows[:10]
        html = '<table style="font-size:12px"><tr><th>#</th><th>Pos</th><th>Pilot</th><th>Score</th><th>CIVL</th></tr>'
        for i, r in enumerate(head, 1):
            html += (f'<tr><td>{i}</td><td>{r.get("position","")}</td>'
                     f'<td>{r.get("first_name","")} {r.get("last_name","")}</td>'
                     f'<td>{r.get("score","")}</td><td>{r.get("civl_id","")}</td></tr>')
        html += '</table>'
        if len(rows) > 10:
            html += f'<p>… plus {len(rows) - 10} more</p>'
        return format_html(html)
    payload_preview.short_description = 'Preview (first 10 rows)'
