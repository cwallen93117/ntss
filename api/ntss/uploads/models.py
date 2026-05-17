"""
Submission FSM for organizer-uploaded competition results.

Flow:
  PENDING_ADMIN_REVIEW  ─┬→ APPROVED   (admin clicks Approve; merge into core tables)
                         ╰→ REJECTED   (admin clicks Reject + reason)

Phase 4 starter intentionally skips:
  - DRAFT / CONFIRMED_BY_ORGANIZER intermediate states (orgs submit complete)
  - Magic-link auth (no SMTP wired yet — submissions are public POST for now)
  - Per-organizer trust verification

These reactivate when Phase 4-full lands.
"""
from django.db import models
from django.utils import timezone

from ntss.core.models import GliderClass


class SubmissionState(models.TextChoices):
    PENDING = 'pending',  'Pending admin review'
    APPROVED = 'approved', 'Approved'
    REJECTED = 'rejected', 'Rejected'


class SubmissionFormat(models.TextChoices):
    MANUAL = 'manual', 'Manual entry'
    CSV    = 'csv',    'CSV upload'
    FSDB   = 'fsdb',   'FSDB XML (FS scoring program)'
    AIRSCORE = 'airscore', 'Airscore JSON'
    PDF    = 'pdf',    'PDF results sheet'


class Submission(models.Model):
    """
    A single competition's results, uploaded by an organizer, pending review.

    The `payload` JSON is the canonical normalized form regardless of upload
    format. Parsers produce it from CSV / FSDB / Airscore / PDF; the manual
    entry form produces it directly.

    Schema of `payload`:
        {
          "results": [
            {"position": 1, "first_name": "Sam", "last_name": "Smith",
             "civl_id": 12345, "score": 945},
            ...
          ]
        }
    """
    state = models.CharField(max_length=16, choices=SubmissionState.choices,
                             default=SubmissionState.PENDING, db_index=True)
    format = models.CharField(max_length=16, choices=SubmissionFormat.choices,
                              default=SubmissionFormat.MANUAL)

    # Competition metadata
    hgclass = models.IntegerField(choices=GliderClass.choices, default=GliderClass.PARAGLIDING)
    title = models.CharField(max_length=128)
    first_day = models.DateField()
    last_day = models.DateField()
    foreign_comp = models.BooleanField(default=False)
    civl_id = models.IntegerField(null=True, blank=True)
    sum_task_win = models.IntegerField(default=0)
    winner_score = models.IntegerField(default=0)
    notes = models.TextField(blank=True, default='')

    # Submitter (no auth yet — capture name + email so admin has someone to email back)
    organizer_name = models.CharField(max_length=128, blank=True, default='')
    organizer_email = models.EmailField(blank=True, default='')
    organizer_phone = models.CharField(max_length=32, blank=True, default='')

    # Payload (normalized) and optional original file
    payload = models.JSONField(default=dict)
    raw_filename = models.CharField(max_length=256, blank=True, default='')
    raw_content = models.BinaryField(null=True, blank=True)

    # Linkage to created Competition once approved
    created_competition = models.ForeignKey(
        'core.Competition', null=True, blank=True,
        on_delete=models.SET_NULL, related_name='source_submissions',
    )

    # Lifecycle
    submitted_at = models.DateTimeField(default=timezone.now, db_index=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewer = models.CharField(max_length=128, blank=True, default='',
                                help_text='Admin username at time of review')
    reject_reason = models.TextField(blank=True, default='')

    class Meta:
        db_table = 'submissions'
        indexes = [
            models.Index(fields=['state', 'submitted_at']),
        ]
        ordering = ('-submitted_at',)

    def __str__(self):
        return f'[{self.get_state_display()}] {self.title} ({self.first_day})'

    @property
    def num_results(self) -> int:
        return len(self.payload.get('results', []) or [])
