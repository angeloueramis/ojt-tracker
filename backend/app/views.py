"""Page views + JSON API. Every API view returns {"ok": bool, ...}."""
import csv
import json
import os
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.db import IntegrityError, transaction
from django.db.models import Count, DurationField, ExpressionWrapper, F, Max, Q, Sum
from django.db.models.functions import TruncWeek
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import StudentRegisterForm, validate_pdf_upload
from .models import HOURS_EXPR, Placement, Report, TimeLog, compute_risk, to_hours


# Same duration maths as models.HOURS_EXPR, but reached through the Placement -> logs relation.
LOG_HOURS_EXPR = ExpressionWrapper(F("logs__clock_out") - F("logs__clock_in"), output_field=DurationField())


# ------------------------------------------------------------------ helpers
def ok(**data):
    return JsonResponse({"ok": True, **data})


def fail(message, status=400, **extra):
    return JsonResponse({"ok": False, "error": message, **extra}, status=status)


def read_json(request):
    try:
        return json.loads(request.body.decode() or "{}")
    except (ValueError, UnicodeDecodeError):
        return None


def student_placement(request):
    return Placement.objects.select_related("company", "advisor").filter(student=request.user).first()


def advisor_placements(request):
    return Placement.objects.filter(advisor=request.user).select_related("student", "company")


def log_to_dict(log, include_student=False):
    d = {
        "id": log.id,
        "clock_in": timezone.localtime(log.clock_in).strftime("%b %d, %Y %I:%M %p"),
        "clock_out": timezone.localtime(log.clock_out).strftime("%I:%M %p") if log.clock_out else None,
        "hours": log.hours,
        "tasks": log.tasks,
        "status": log.status,
        "remarks": log.remarks,
    }
    if include_student:
        d["student"] = log.placement.student.display_name
        d["student_number"] = log.placement.student.student_number or ""
        d["company"] = log.placement.company.name
    return d


def report_to_dict(r, include_student=False):
    d = {
        "id": r.id, "week_number": r.week_number, "original_name": r.original_name,
        "size_kb": round(r.size_bytes / 1024, 1),
        "uploaded_at": timezone.localtime(r.uploaded_at).strftime("%b %d, %Y %I:%M %p"),
        "grade": r.grade, "feedback": r.feedback,
        "download_url": f"/reports/{r.id}/download/",
    }
    if include_student:
        d["student"] = r.placement.student.display_name
    return d


# ------------------------------------------------------------------- pages
def home(request):
    return redirect("advisor_dashboard" if request.user.role == "advisor" else "student_dashboard")


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = StudentRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
        login(request, user)
        messages.success(request, "Welcome! Your OJT placement has been created.")
        return redirect("home")
    return render(request, "registration/register.html", {"form": form})


def student_dashboard(request):
    return render(request, "student_dashboard.html", {"placement": student_placement(request)})


def advisor_dashboard(request):
    return render(request, "advisor_dashboard.html")


def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_404(request, exception=None):
    return render(request, "404.html", status=404)


# ------------------------------------------------------------ student API
@require_POST
def api_clock_in(request):
    placement = student_placement(request)
    if not placement:
        return fail("No OJT placement is assigned to your account.")
    try:
        with transaction.atomic():
            log = TimeLog.objects.create(placement=placement, clock_in=timezone.now())
    except IntegrityError:                       # DB constraint: one open session per placement
        return fail("You are already clocked in.", status=409)
    return ok(message="Clocked in. Have a productive shift!", log=log_to_dict(log))


@require_POST
def api_clock_out(request):
    placement = student_placement(request)
    if not placement:
        return fail("No OJT placement is assigned to your account.")
    data = read_json(request)
    if data is None:
        return fail("Invalid JSON body.")
    tasks = str(data.get("tasks", "")).strip()
    if len(tasks) < 5:
        return fail("Describe what you worked on (at least 5 characters).", field="tasks")
    if len(tasks) > 2000:
        return fail("Task description is too long (max 2000 characters).", field="tasks")
    with transaction.atomic():
        log = (TimeLog.objects.select_for_update()
               .filter(placement=placement, clock_out__isnull=True).first())
        if not log:
            return fail("You are not clocked in.", status=409)
        now = timezone.now()
        if now <= log.clock_in:
            return fail("Clock-out must be after clock-in.")
        log.clock_out, log.tasks = now, tasks
        log.save(update_fields=["clock_out", "tasks"])
    return ok(message=f"Clocked out. {log.hours} hour(s) submitted for review.", log=log_to_dict(log))


@require_GET
def api_student_summary(request):
    p = student_placement(request)
    if not p:
        return fail("No OJT placement is assigned to your account.", status=404)
    weekly = (p.logs.filter(clock_out__isnull=False)
              .annotate(week=TruncWeek("clock_in")).values("week").order_by("week")
              .annotate(approved=Sum(HOURS_EXPR, filter=Q(status="approved")),
                        pending=Sum(HOURS_EXPR, filter=Q(status="pending"))))
    open_log = p.logs.filter(clock_out__isnull=True).first()
    return ok(
        approved_hours=p.approved_hours, pending_hours=p.pending_hours,
        required_hours=p.required_hours, percent=p.percent_complete, risk=p.risk_status,
        open_session=log_to_dict(open_log) if open_log else None,
        open_since=timezone.localtime(open_log.clock_in).isoformat() if open_log else None,
        chart={
            "labels": [w["week"].strftime("%b %d") for w in weekly],
            "approved": [to_hours(w["approved"]) for w in weekly],
            "pending": [to_hours(w["pending"]) for w in weekly],
        },
    )


@require_GET
def api_student_logs(request):
    p = student_placement(request)
    if not p:
        return ok(logs=[])
    qs = p.logs.all()
    status = request.GET.get("status", "")
    if status in dict(TimeLog.Status.choices):
        qs = qs.filter(status=status)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(tasks__icontains=q)
    return ok(logs=[log_to_dict(l) for l in qs[:200]])


@require_http_methods(["DELETE"])
def api_student_log_delete(request, log_id):
    p = student_placement(request)
    log = get_object_or_404(TimeLog, id=log_id, placement=p) if p else None
    if not log:
        return fail("Log not found.", status=404)
    if log.status != TimeLog.Status.PENDING or log.clock_out is None:
        return fail("Only pending, completed logs can be deleted.", status=409)
    log.delete()
    return ok(message="Log deleted.")


@require_http_methods(["GET", "POST"])
def api_student_reports(request):
    p = student_placement(request)
    if not p:
        return fail("No OJT placement is assigned to your account.", status=404)
    if request.method == "GET":
        return ok(reports=[report_to_dict(r) for r in p.reports.all()])

    # ---- POST: upload with full validation ----
    try:
        week = int(request.POST.get("week_number", ""))
    except ValueError:
        return fail("Week number must be a whole number.", field="week_number")
    if not 1 <= week <= 52:
        return fail("Week number must be between 1 and 52.", field="week_number")
    upload = request.FILES.get("file")
    errors = validate_pdf_upload(upload)
    if errors:
        return fail(" ".join(errors), field="file")

    existing = p.reports.filter(week_number=week).first()
    if existing and existing.grade is not None:
        return fail("This week's report has already been graded and can no longer be replaced.", status=409)

    rel_path = f"placement_{p.id}/week_{week}.pdf"          # server-generated name (never trust upload.name)
    dest = Path(settings.PROTECTED_MEDIA_ROOT) / rel_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as fh:
        for chunk in upload.chunks():
            fh.write(chunk)
    Report.objects.update_or_create(
        placement=p, week_number=week,
        defaults={"stored_path": rel_path, "original_name": os.path.basename(upload.name)[:255],
                  "size_bytes": upload.size},
    )
    return ok(message=f"Week {week} report uploaded.")


# ------------------------------------------------------------ advisor API
def _student_rows(request):
    qs = advisor_placements(request).annotate(
        approved=Sum(LOG_HOURS_EXPR, filter=Q(logs__status="approved", logs__clock_out__isnull=False)),
        pending_count=Count("logs", filter=Q(logs__status="pending", logs__clock_out__isnull=False), distinct=True),
        last_log=Max("logs__clock_in"),
    )
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(student__first_name__icontains=q) | Q(student__last_name__icontains=q)
                       | Q(student__student_number__icontains=q) | Q(company__name__icontains=q))
    rows = []
    for p in qs:
        approved = to_hours(p.approved)
        rows.append({
            "id": p.id, "student": p.student.display_name, "student_number": p.student.student_number or "",
            "company": p.company.name, "approved_hours": approved, "required_hours": p.required_hours,
            "percent": min(100.0, round(approved / p.required_hours * 100, 1)),
            "pending_logs": p.pending_count, "risk": compute_risk(p, approved, p.last_log),
        })
    risk = request.GET.get("risk", "")
    if risk in ("on_track", "at_risk", "completed"):
        rows = [r for r in rows if r["risk"] == risk]
    return rows


@require_GET
def api_advisor_students(request):
    return ok(students=_student_rows(request))


@require_GET
def api_advisor_chart(request):
    rows = _student_rows(request)
    risk_counts = {"on_track": 0, "at_risk": 0, "completed": 0}
    for r in rows:
        risk_counts[r["risk"]] += 1
    return ok(labels=[r["student"] for r in rows], percent=[r["percent"] for r in rows],
              approved=[r["approved_hours"] for r in rows], risk_counts=risk_counts)


@require_GET
def api_advisor_logs(request):
    qs = (TimeLog.objects.filter(placement__advisor=request.user, clock_out__isnull=False)
          .select_related("placement__student", "placement__company"))
    status = request.GET.get("status", "pending")
    if status in dict(TimeLog.Status.choices):
        qs = qs.filter(status=status)
    return ok(logs=[log_to_dict(l, include_student=True) for l in qs[:200]])


@require_POST
def api_advisor_log_review(request, log_id):
    # Object-level authorization: the log must belong to one of THIS advisor's students (prevents IDOR).
    log = get_object_or_404(TimeLog, id=log_id, placement__advisor=request.user, clock_out__isnull=False)
    data = read_json(request)
    if data is None:
        return fail("Invalid JSON body.")
    action = data.get("action")
    if action not in ("approve", "reject"):
        return fail("Action must be 'approve' or 'reject'.")
    remarks = str(data.get("remarks", "")).strip()[:255]
    if action == "reject" and not remarks:
        return fail("Please give a reason when rejecting a log.", field="remarks")
    log.status = TimeLog.Status.APPROVED if action == "approve" else TimeLog.Status.REJECTED
    log.reviewed_by, log.reviewed_at, log.remarks = request.user, timezone.now(), remarks
    log.save(update_fields=["status", "reviewed_by", "reviewed_at", "remarks"])
    return ok(message=f"Log {log.get_status_display().lower()}.", log=log_to_dict(log, include_student=True))


@require_GET
def api_advisor_reports(request):
    qs = (Report.objects.filter(placement__advisor=request.user)
          .select_related("placement__student").order_by("grade", "-uploaded_at"))
    return ok(reports=[report_to_dict(r, include_student=True) for r in qs[:200]])


@require_POST
def api_advisor_report_grade(request, report_id):
    report = get_object_or_404(Report, id=report_id, placement__advisor=request.user)
    data = read_json(request)
    if data is None:
        return fail("Invalid JSON body.")
    try:
        grade = int(data.get("grade"))
    except (TypeError, ValueError):
        return fail("Grade must be a whole number.", field="grade")
    if not 0 <= grade <= 100:
        return fail("Grade must be between 0 and 100.", field="grade")
    report.grade, report.feedback = grade, str(data.get("feedback", "")).strip()[:500]
    report.graded_by, report.graded_at = request.user, timezone.now()
    report.save(update_fields=["grade", "feedback", "graded_by", "graded_at"])
    return ok(message="Grade saved.", report=report_to_dict(report, include_student=True))


# ------------------------------------------------------ shared / downloads
def download_report(request, report_id):
    report = get_object_or_404(Report.objects.select_related("placement"), id=report_id)
    p = report.placement
    allowed = (request.user.is_student and p.student_id == request.user.id) or \
              (request.user.is_advisor and p.advisor_id == request.user.id)
    if not allowed:
        return render(request, "403.html", status=403)
    path = Path(settings.PROTECTED_MEDIA_ROOT) / report.stored_path
    if not path.is_file():
        raise Http404("File missing.")
    return FileResponse(open(path, "rb"), as_attachment=True, filename=f"week_{report.week_number}_report.pdf",
                        content_type="application/pdf")


def _csv_safe(value):
    """Neutralise CSV/Excel formula injection."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def export_logs_csv(request):
    """Extra credit: CSV export of every log for this advisor's students."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="ojt_logs.csv"'
    writer = csv.writer(response)
    writer.writerow(["Student", "Student No.", "Company", "Clock in", "Clock out", "Hours", "Status", "Tasks", "Remarks"])
    logs = (TimeLog.objects.filter(placement__advisor=request.user)
            .select_related("placement__student", "placement__company").order_by("placement__student__last_name", "clock_in"))
    for l in logs:
        writer.writerow([_csv_safe(x) for x in (
            l.placement.student.display_name, l.placement.student.student_number, l.placement.company.name,
            timezone.localtime(l.clock_in).strftime("%Y-%m-%d %H:%M"),
            timezone.localtime(l.clock_out).strftime("%Y-%m-%d %H:%M") if l.clock_out else "",
            l.hours, l.status, l.tasks, l.remarks)])
    return response
