from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditLog, Company, Placement, Report, TimeLog, User


@admin.register(User)
class AppUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("OJT profile", {"fields": ("role", "student_number")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("OJT profile", {"fields": ("role", "student_number")}),)
    list_display = ("username", "first_name", "last_name", "role", "is_active")
    list_filter = ("role", "is_active")


admin.site.register(Company)
admin.site.register(Placement)
admin.site.register(TimeLog)
admin.site.register(Report)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "ip_address", "method", "action", "status_code")
    list_filter = ("method", "status_code")
    readonly_fields = [f.name for f in AuditLog._meta.fields]
