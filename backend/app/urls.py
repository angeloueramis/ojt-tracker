from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),

    # auth
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),   # POST only (Django 5-safe)
    path("register/", views.register, name="register"),

    # pages
    path("student/", views.student_dashboard, name="student_dashboard"),
    path("advisor/", views.advisor_dashboard, name="advisor_dashboard"),
    path("advisor/export/logs.csv", views.export_logs_csv, name="export_logs_csv"),
    path("reports/<int:report_id>/download/", views.download_report, name="download_report"),

    # student API
    path("api/student/clock-in/", views.api_clock_in),
    path("api/student/clock-out/", views.api_clock_out),
    path("api/student/summary/", views.api_student_summary),
    path("api/student/logs/", views.api_student_logs),
    path("api/student/logs/<int:log_id>/", views.api_student_log_delete),
    path("api/student/reports/", views.api_student_reports),

    # advisor API
    path("api/advisor/students/", views.api_advisor_students),
    path("api/advisor/chart/", views.api_advisor_chart),
    path("api/advisor/logs/", views.api_advisor_logs),
    path("api/advisor/logs/<int:log_id>/review/", views.api_advisor_log_review),
    path("api/advisor/reports/", views.api_advisor_reports),
    path("api/advisor/reports/<int:report_id>/grade/", views.api_advisor_report_grade),
]
