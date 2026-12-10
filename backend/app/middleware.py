"""
Custom middleware
1. RateLimitMiddleware   - per-IP request throttling (HTTP 429)          [extra credit]
2. RoleAccessMiddleware  - Role-Based Access Control                      [required]
      * unauthenticated  -> redirect to /login/ (HTTP 401 JSON for /api/)
      * wrong role       -> HTTP 403 Forbidden
3. AuditLogMiddleware    - writes sensitive actions to AuditLog table     [extra credit]
"""
import logging

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import redirect, render

logger = logging.getLogger(__name__)


def client_ip(request):
    # REMOTE_ADDR only. Do not trust X-Forwarded-For unless you control the proxy.
    return request.META.get("REMOTE_ADDR")


def wants_json(request):
    return request.path.startswith("/api/")


# ------------------------------------------------------------------ rate limit
class RateLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/static/"):
            return self.get_response(request)

        limit = settings.RATE_LIMIT_REQUESTS
        window = settings.RATE_LIMIT_WINDOW_SECONDS
        key = f"rl:{client_ip(request)}"
        cache.add(key, 0, timeout=window)          # starts the window only once
        try:
            count = cache.incr(key)
        except ValueError:                          # key expired between add() and incr()
            cache.set(key, 1, timeout=window)
            count = 1

        if count > limit:
            msg = "Too many requests. Please slow down and try again shortly."
            if wants_json(request):
                resp = JsonResponse({"ok": False, "error": msg}, status=429)
            else:
                from django.http import HttpResponse
                resp = HttpResponse(msg, status=429, content_type="text/plain")
            resp["Retry-After"] = str(window)
            return resp
        return self.get_response(request)


# ----------------------------------------------------------------------- RBAC
class RoleAccessMiddleware:
    PUBLIC_PREFIXES = ("/login/", "/register/", "/static/", "/admin/")
    ROLE_PREFIXES = (
        ("/student/", "student"),
        ("/api/student/", "student"),
        ("/advisor/", "advisor"),
        ("/api/advisor/", "advisor"),
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if path.startswith(self.PUBLIC_PREFIXES):
            return self.get_response(request)

        user = request.user
        if not user.is_authenticated:
            if wants_json(request):
                return JsonResponse({"ok": False, "error": "Authentication required."}, status=401)
            return redirect(f"{settings.LOGIN_URL}?next={path}")

        for prefix, role in self.ROLE_PREFIXES:
            if path.startswith(prefix) and user.role != role:
                if wants_json(request):
                    return JsonResponse({"ok": False, "error": "You do not have permission to do that."}, status=403)
                return render(request, "403.html", status=403)
        return self.get_response(request)


# ----------------------------------------------------------------- audit log
class AuditLogMiddleware:
    SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
    # Read-only requests that are still sensitive enough to log.
    ALWAYS_LOG = ("/advisor/export/", "/reports/")

    ACTIONS = (
        ("/login/", "login_attempt"),
        ("/register/", "register"),
        ("/logout/", "logout"),
        ("/api/student/clock-in/", "clock_in"),
        ("/api/student/clock-out/", "clock_out"),
        ("/api/student/reports/", "report_upload"),
        ("/api/student/logs/", "log_delete"),
        ("/api/advisor/logs/", "log_review"),
        ("/api/advisor/reports/", "report_grade"),
        ("/advisor/export/", "csv_export"),
        ("/reports/", "report_download"),
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            self.record(request, response)
        except Exception:                                # logging must never break a request
            logger.exception("Audit log failed")
        return response

    def record(self, request, response):
        path = request.path
        if path.startswith(("/static/", "/admin/jsi18n")):
            return
        sensitive_read = request.method in self.SAFE_METHODS and path.startswith(self.ALWAYS_LOG)
        if request.method in self.SAFE_METHODS and not sensitive_read:
            return
        action = next((name for prefix, name in self.ACTIONS if path.startswith(prefix)), "other_write")
        from .models import AuditLog          # local import: avoids app-registry issues at startup
        user = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
        AuditLog.objects.create(user=user, ip_address=client_ip(request), method=request.method,
                                path=path[:255], action=action, status_code=response.status_code)
