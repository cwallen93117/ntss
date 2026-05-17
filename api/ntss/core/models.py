"""
Django models for the NTSS data layer.

These mirror the legacy MySQL schema (see ntss3/drwsetup.php and the queries
actually issued by recalc.php / editresults.php / etc.) closely enough that
import_legacy.py can map columns 1:1, while improving:

  - snake_case naming
  - explicit foreign keys instead of bare integer IDs
  - DB-side uniqueness constraints
  - choice constants for the glider class
  - timezone-aware datetimes where it matters

The `hgclass` field appears on most tables in the legacy schema and acts
effectively as a tenant key (paragliding vs. HG-flex vs. HG-rigid each have
their own pilot pool, their own competitions, and their own rankings). We
keep it as an explicit column rather than splitting into separate apps.
"""
from django.db import models
from django.utils import timezone


# ---------------------------------------------------------------------------
# Class enum (constants.php — HGCLASS values)
# ---------------------------------------------------------------------------

class GliderClass(models.IntegerChoices):
    HG_FLEX     = 1, 'Class 1 (Flex)'
    PARAGLIDING = 3, 'Class 3 (Paragliding)'
    HG_RIGID    = 5, 'Class 5 (Rigid)'


# ---------------------------------------------------------------------------
# Globals — legacy `globals` table; key/value config per class
# ---------------------------------------------------------------------------

class Global(models.Model):
    """Legacy `globals` table — class-scoped key/value config (e.g. lastUpdate)."""
    hgclass = models.IntegerField(choices=GliderClass.choices, db_column='class')
    field = models.CharField(max_length=32)
    value = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = 'globals'
        constraints = [
            models.UniqueConstraint(fields=['hgclass', 'field'], name='globals_class_field_uq'),
        ]

    def __str__(self):
        return f'[{self.get_hgclass_display()}] {self.field}={self.value!r}'


# ---------------------------------------------------------------------------
# Pilot — legacy `pilots`
# Cached top-4 selection columns are denormalized aggregates (recalc fills them)
# ---------------------------------------------------------------------------

class Pilot(models.Model):
    hgclass = models.IntegerField(choices=GliderClass.choices, db_column='class')
    civl_id = models.IntegerField(null=True, blank=True, db_index=True)
    search_term = models.CharField(max_length=64, blank=True, default='')
    last_name = models.CharField(max_length=64)
    first_name = models.CharField(max_length=64)
    is_foreign = models.BooleanField(
        default=False,
        help_text='True if pilot is a non-US national. Admin-managed; defaults to False (US).',
    )
    points = models.SmallIntegerField(null=True, blank=True)

    # Cached best-4 (filled by recalc); NULL if not yet calculated
    comp1 = models.ForeignKey('Competition', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    comp1_pts = models.SmallIntegerField(null=True, blank=True)
    comp2 = models.ForeignKey('Competition', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    comp2_pts = models.SmallIntegerField(null=True, blank=True)
    comp3 = models.ForeignKey('Competition', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    comp3_pts = models.SmallIntegerField(null=True, blank=True)
    comp4 = models.ForeignKey('Competition', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    comp4_pts = models.SmallIntegerField(null=True, blank=True)

    class Meta:
        db_table = 'pilots'
        indexes = [
            models.Index(fields=['hgclass', 'last_name', 'first_name']),
        ]

    def __str__(self):
        return f'{self.first_name} {self.last_name}'


# ---------------------------------------------------------------------------
# UsPointsPilot — legacy `usPointsPilots`
# Per-year manual override marking which pilots qualify for "US bring points"
# ---------------------------------------------------------------------------

class UsPointsPilot(models.Model):
    hgclass = models.IntegerField(choices=GliderClass.choices, db_column='class')
    year = models.SmallIntegerField()
    civl_id = models.IntegerField(null=True, blank=True)
    last_name = models.CharField(max_length=64)
    first_name = models.CharField(max_length=64)
    bring = models.SmallIntegerField(help_text='Whether this pilot qualifies to bring US points this year (legacy 0/1)')

    class Meta:
        db_table = 'us_points_pilots'
        indexes = [models.Index(fields=['hgclass', 'year'])]


# ---------------------------------------------------------------------------
# Competition — legacy `competitions`
# ---------------------------------------------------------------------------

class Competition(models.Model):
    hgclass = models.IntegerField(choices=GliderClass.choices, db_column='class')
    title = models.CharField(max_length=128)
    released = models.BooleanField(
        default=False,
        help_text='Once released, the competition contributes to rankings. '
                  'Set by admin after organizer submission is approved.',
    )
    first_day = models.DateField()
    last_day = models.DateField()

    foreign_comp = models.BooleanField(default=False, help_text='True if outside USA/Canada/Mexico')
    civl_id = models.IntegerField(null=True, blank=True, help_text='CIVL competition ID, if registered')

    # Filled / refreshed by recalc
    brought_pts = models.SmallIntegerField(default=0)
    sum_task_win = models.IntegerField(default=0, help_text='Sum of all task winners scores')
    winner_score = models.IntegerField(default=0, help_text='Overall comp winner score')
    pilots = models.SmallIntegerField(default=0, help_text='Total pilot count (US + foreign)')
    ntss_pilots = models.TextField(blank=True, default='', help_text='Top-15 contributors text shown to users')
    notes = models.TextField(blank=True, default='')

    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'competitions'
        indexes = [
            models.Index(fields=['hgclass', 'last_day']),
            models.Index(fields=['hgclass', 'released', 'last_day']),
        ]

    def __str__(self):
        return f'{self.title} ({self.first_day} – {self.last_day})'


# ---------------------------------------------------------------------------
# Result — legacy `results`. One row per US pilot per competition.
# ---------------------------------------------------------------------------

class Result(models.Model):
    hgclass = models.IntegerField(choices=GliderClass.choices, db_column='class')
    competition = models.ForeignKey(Competition, on_delete=models.CASCADE, related_name='results')
    pilot = models.ForeignKey(Pilot, on_delete=models.PROTECT, related_name='results')
    position = models.SmallIntegerField()
    score = models.IntegerField()
    ntss_pts = models.SmallIntegerField(default=0, help_text='NTSS points awarded; recalc-managed')

    class Meta:
        db_table = 'results'
        constraints = [
            models.UniqueConstraint(fields=['competition', 'pilot'], name='results_comp_pilot_uq'),
        ]
        indexes = [
            models.Index(fields=['hgclass', 'competition']),
        ]


# ---------------------------------------------------------------------------
# Participant — legacy `participants`. Both foreign (ntssId=0) and US.
# Used for competition brought-points calculation.
# ---------------------------------------------------------------------------

class Participant(models.Model):
    competition = models.ForeignKey(Competition, on_delete=models.CASCADE, related_name='participants')
    # Legacy: ntssId=0 means foreign participant; otherwise -> pilots.id
    pilot = models.ForeignKey(Pilot, null=True, blank=True, on_delete=models.PROTECT, related_name='participations',
                              help_text='NULL for foreign pilots not in our pilot table')
    civl_id = models.IntegerField(null=True, blank=True, help_text='CIVL pilot ID; for foreign participants')
    civl_name = models.CharField(max_length=128, blank=True, default='', help_text='Display name for foreign participants')
    points = models.SmallIntegerField(default=0, help_text='Brought points (FAI-rank for foreign, NTSS-rank for US)')

    class Meta:
        db_table = 'participants'
        indexes = [models.Index(fields=['competition'])]


# ---------------------------------------------------------------------------
# PilotRanking — legacy `pilotrankings`. Monthly snapshot.
# ---------------------------------------------------------------------------

class PilotRanking(models.Model):
    hgclass = models.IntegerField(choices=GliderClass.choices, db_column='class')
    rank_date = models.DateField(help_text='First-of-month for the snapshot')
    pilot = models.ForeignKey(Pilot, on_delete=models.CASCADE, related_name='rankings')
    rank = models.SmallIntegerField()
    points = models.SmallIntegerField()

    comp1 = models.ForeignKey(Competition, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    comp1_pts = models.SmallIntegerField(null=True, blank=True)
    comp2 = models.ForeignKey(Competition, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    comp2_pts = models.SmallIntegerField(null=True, blank=True)
    comp3 = models.ForeignKey(Competition, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    comp3_pts = models.SmallIntegerField(null=True, blank=True)
    comp4 = models.ForeignKey(Competition, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    comp4_pts = models.SmallIntegerField(null=True, blank=True)

    class Meta:
        db_table = 'pilot_rankings'
        constraints = [
            models.UniqueConstraint(fields=['hgclass', 'rank_date', 'pilot'], name='pilot_rankings_uq'),
        ]
        indexes = [
            models.Index(fields=['hgclass', 'rank_date', 'rank']),
        ]


# ---------------------------------------------------------------------------
# AuditLog — replaces the legacy plain-text ntssSiteLog.txt
# ---------------------------------------------------------------------------

class AuditLog(models.Model):
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)
    actor = models.CharField(max_length=128, blank=True, default='', help_text='Username or "system"')
    hgclass = models.IntegerField(choices=GliderClass.choices, null=True, blank=True, db_column='class')
    action = models.CharField(max_length=64)
    target_type = models.CharField(max_length=32, blank=True, default='')
    target_id = models.CharField(max_length=64, blank=True, default='')
    detail = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'audit_log'
        indexes = [
            models.Index(fields=['action', 'timestamp']),
            models.Index(fields=['target_type', 'target_id']),
        ]


# ---------------------------------------------------------------------------
# Profile — extends Django's built-in auth.User with role + organizer_verified
# ---------------------------------------------------------------------------

class Profile(models.Model):
    """
    Extends auth.User with NTSS-specific fields. Created automatically by a
    post_save signal (see signals.py); existing users get one via the
    `ensure_profiles` data migration.

    Roles:
      - VIEWER     — default for new accounts; read-only.
      - ORGANIZER  — can submit competition results once `organizer_verified=True`.
      - ADMIN      — can review submissions, edit pilots/comps. May be class-scoped.
    """
    class Role(models.TextChoices):
        VIEWER    = 'viewer',    'Viewer'
        ORGANIZER = 'organizer', 'Organizer'
        ADMIN     = 'admin',     'Admin'

    user = models.OneToOneField(
        'auth.User', on_delete=models.CASCADE, related_name='profile',
    )
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.VIEWER)
    organizer_verified = models.BooleanField(
        default=False,
        help_text='For ORGANIZER role: admin must verify before submissions can be approved.',
    )
    hgclass = models.IntegerField(
        choices=GliderClass.choices, null=True, blank=True,
        help_text='Class scope for ADMIN. NULL for super-admin / cross-class.',
    )

    class Meta:
        db_table = 'auth_profile'

    def __str__(self):
        return f'{self.user.username} ({self.role})'

    @property
    def is_verified_organizer(self) -> bool:
        return self.role == self.Role.ORGANIZER and self.organizer_verified

    # Class scope semantics for ADMIN reviewers:
    #   hgclass is None         -> super-admin / cross-class chair (all classes)
    #   hgclass == PARAGLIDING  -> PG committee chair (class 3 only)
    #   hgclass in {HG_FLEX, HG_RIGID} -> HG committee chair (both HG classes)
    HG_DISCIPLINE_CLASSES = (GliderClass.HG_FLEX, GliderClass.HG_RIGID)
    PG_DISCIPLINE_CLASSES = (GliderClass.PARAGLIDING,)

    def reviewable_classes(self):
        """Tuple of GliderClass values this profile can approve, or None for unlimited."""
        if self.role != self.Role.ADMIN:
            return ()
        if self.hgclass is None:
            return None
        if self.hgclass == GliderClass.PARAGLIDING:
            return self.PG_DISCIPLINE_CLASSES
        if self.hgclass in self.HG_DISCIPLINE_CLASSES:
            return self.HG_DISCIPLINE_CLASSES
        return ()

    def can_review_class(self, hgclass: int) -> bool:
        allowed = self.reviewable_classes()
        return allowed is None or hgclass in allowed
