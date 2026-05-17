"""Admin queue for organizer-submitted competition results."""
from django.contrib import admin, messages
from django.utils.html import format_html

from ntss.core.models import Profile

from .models import Submission, SubmissionState
from .services import approve_submission, reject_submission


def _allowed_classes(user):
    """Return tuple of hgclass values this user can review, or None for unlimited.

    Super-admins (is_superuser) review everything. Otherwise we defer to the
    user's Profile: a PG committee chair can only approve class 3 events,
    an HG committee chair can only approve class 1 / class 5 events, and a
    cross-class admin (Profile.hgclass=NULL) can approve all.
    """
    if user.is_superuser:
        return None
    try:
        profile = user.profile
    except Profile.DoesNotExist:
        return ()
    return profile.reviewable_classes()


def _filter_to_reviewable(queryset, user):
    allowed = _allowed_classes(user)
    if allowed is None:
        return queryset
    return queryset.filter(hgclass__in=allowed)


@admin.action(description='Approve selected submissions (creates Competition + Results)')
def approve_action(modeladmin, request, queryset):
    allowed = _allowed_classes(request.user)
    ok, fail, skipped = 0, 0, 0
    for sub in queryset:
        if allowed is not None and sub.hgclass not in allowed:
            skipped += 1
            messages.warning(
                request,
                f'#{sub.id} {sub.title}: skipped — your committee role does not cover this class.',
            )
            continue
        try:
            approve_submission(sub, reviewer=request.user.username or 'admin')
            ok += 1
        except Exception as e:  # noqa: BLE001
            fail += 1
            messages.error(request, f'#{sub.id} {sub.title}: {e}')
    if ok:
        messages.success(request, f'Approved {ok} submission(s).')
    if fail:
        messages.warning(request, f'{fail} failure(s) - see errors above.')
    if skipped:
        messages.info(request, f'{skipped} submission(s) skipped (outside your committee scope).')


@admin.action(description='Reject selected submissions (set reject reason in change form first)')
def reject_action(modeladmin, request, queryset):
    allowed = _allowed_classes(request.user)
    n, skipped = 0, 0
    for sub in queryset:
        if allowed is not None and sub.hgclass not in allowed:
            skipped += 1
            messages.warning(
                request,
                f'#{sub.id} {sub.title}: skipped - your committee role does not cover this class.',
            )
            continue
        try:
            reject_submission(sub, reviewer=request.user.username or 'admin',
                              reason=sub.reject_reason or 'No reason provided')
            n += 1
        except Exception as e:  # noqa: BLE001
            messages.error(request, f'#{sub.id}: {e}')
    if n:
        messages.success(request, f'Rejected {n} submission(s).')
    if skipped:
        messages.info(request, f'{skipped} submission(s) skipped (outside your committee scope).')


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ('id', 'state', 'title', 'hgclass', 'first_day', 'last_day',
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
        ('Submitter', {'fields': ('organizer_name', 'organizer_email', 'organizer_phone',
                                  'format', 'raw_filename', 'submitted_at')}),
        ('Results payload', {'fields': ('num_results', 'payload_preview', 'payload')}),
    )

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return _filter_to_reviewable(qs, request.user)

    def has_change_permission(self, request, obj=None):
        base = super().has_change_permission(request, obj)
        if not base or obj is None:
            return base
        allowed = _allowed_classes(request.user)
        if allowed is None:
            return True
        return obj.hgclass in allowed

    def has_delete_permission(self, request, obj=None):
        base = super().has_delete_permission(request, obj)
        if not base or obj is None:
            return base
        allowed = _allowed_classes(request.user)
        if allowed is None:
            return True
        return obj.hgclass in allowed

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
            html += f'<p>... plus {len(rows) - 10} more</p>'
        return format_html(html)
    payload_preview.short_description = 'Preview (first 10 rows)'
