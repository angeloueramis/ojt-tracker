"""
Relational schema (Third Normal Form)

User ──< Placement >── Company          (a placement links ONE student, ONE advisor, ONE company)
Placement ──< TimeLog                   (clock-in / clock-out sessions)
Placement ──< Report                    (weekly PDF reports + grades)
User ──< AuditLog                       (security log, extra credit)

3NF notes (good for defense):
* Company data lives only in Company (not repeated in every Placement).
* Hours are NEVER stored: they are derived from clock_in/clock_out with ORM
  aggregation, so there are no transitive / derived-data dependencies.
* Every non-key column depends on the key, the whole key, and nothing but the key.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import DurationField, ExpressionWrapper, F, Q, Sum
from django.utils import timezone

HOURS_EXPR = ExpressionWrapper(F("clock_out") - F("clock_in"), output_field=DurationField())


def to_hours(duration):
    """timedelta | None -> float hours (2 dp)."""
    return round(duration.total_seconds() / 3600, 2) if duration else 0.0


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Student Trainee"
        ADVISOR = "advisor", "Faculty Advisor / Industry Mentor"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT, db_index=True)
    student_number = models.CharField(max_length=20, unique=True, null=True, blank=True)

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_advisor(self):
        return self.role == self.Role.ADVISOR

    @property
    def display_name(self):
        return self.get_full_name() or self.username


class Company(models.Model):
    name = models.CharField(max_length=150, unique=True)
    address = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name_plural = "companies"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Placement(models.Model):
    student = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="placement",
                                   limit_choices_to={"role": "student"})
    advisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="advisees",
                                limit_choices_to={"role": "advisor"})
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="placements")
    required_hours = models.PositiveIntegerField(default=486)
    start_date = models.DateField()
    end_date = models.DateField()

    class Meta:
        constraints = [
            models.CheckConstraint(check=Q(end_date__gt=models.F("start_date")), name="placement_end_after_start"),
            models.CheckConstraint(check=Q(required_hours__gt=0), name="placement_required_hours_positive"),
        ]

    def __str__(self):
        return f"{self.student} @ {self.company}"

    # ---- ORM aggregations (automated hour calculation) ----
    def _sum_hours(self, status):
        total = (self.logs.filter(status=status, clock_out__isnull=False)
                 .aggregate(t=Sum(HOURS_EXPR))["t"])
        return to_hours(total)

    @property
    def approved_hours(self):
        return self._sum_hours(TimeLog.Status.APPROVED)

    @property
    def pending_hours(self):
        return self._sum_hours(TimeLog.Status.PENDING)

    @property
    def percent_complete(self):
        return min(100.0, round(self.approved_hours / self.required_hours * 100, 1))

    @property
    def risk_status(self):
        """completed | at_risk | on_track  (used by the advisor's AJAX filter)."""
        last = self.logs.order_by("-clock_in").values_list("clock_in", flat=True).first()
        return compute_risk(self, self.approved_hours, last)


def compute_risk(placement, approved_hours, last_clock_in):
    """Pure function so it can be reused with annotated (single-query) data."""
    if approved_hours >= placement.required_hours:
        return "completed"
    today = timezone.localdate()
    if today < placement.start_date:
        return "on_track"
    span = (placement.end_date - placement.start_date).days or 1
    elapsed = min((today - placement.start_date).days, span)
    expected_pct = elapsed / span * 100
    actual_pct = approved_hours / placement.required_hours * 100
    idle_days = (timezone.now() - last_clock_in).days if last_clock_in else elapsed
    if actual_pct < expected_pct - 20 or idle_days > 7:
        return "at_risk"
    return "on_track"


class TimeLog(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="logs")
    clock_in = models.DateTimeField()
    clock_out = models.DateTimeField(null=True, blank=True)
    tasks = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="reviewed_logs")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    remarks = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-clock_in"]
        indexes = [
            models.Index(fields=["placement", "status"], name="log_placement_status_idx"),
            models.Index(fields=["clock_in"], name="log_clock_in_idx"),
        ]
        constraints = [
            models.CheckConstraint(check=Q(clock_out__isnull=True) | Q(clock_out__gt=F("clock_in")),
                                   name="log_out_after_in"),
            # Only ONE open (not clocked-out) session per placement, enforced by the DB.
            models.UniqueConstraint(fields=["placement"], condition=Q(clock_out__isnull=True),
                                    name="one_open_session_per_placement"),
        ]

    @property
    def duration(self):
        return (self.clock_out - self.clock_in) if self.clock_out else None

    @property
    def hours(self):
        return to_hours(self.duration)


def report_upload_name(placement_id, week):
    return f"placement_{placement_id}/week_{week}.pdf"


class Report(models.Model):
    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="reports")
    week_number = models.PositiveSmallIntegerField()
    stored_path = models.CharField(max_length=255)          # relative to PROTECTED_MEDIA_ROOT
    original_name = models.CharField(max_length=255)
    size_bytes = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)
    grade = models.PositiveSmallIntegerField(null=True, blank=True)
    feedback = models.CharField(max_length=500, blank=True)
    graded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name="graded_reports")
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["week_number"]
        constraints = [
            models.UniqueConstraint(fields=["placement", "week_number"], name="one_report_per_week"),
            models.CheckConstraint(check=Q(grade__isnull=True) | Q(grade__lte=100), name="report_grade_max_100"),
            models.CheckConstraint(check=Q(week_number__gte=1) & Q(week_number__lte=52), name="report_week_range"),
        ]


class AuditLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="audit_entries")
    ip_address = models.GenericIPAddressField(null=True)
    method = models.CharField(max_length=8)
    path = models.CharField(max_length=255)
    action = models.CharField(max_length=60)
    status_code = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
