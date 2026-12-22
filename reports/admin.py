from django.contrib import admin

from .models import Report, StatusHistory


class StatusHistoryInline(admin.TabularInline):
    model = StatusHistory
    extra = 0
    can_delete = False
    readonly_fields = [
        "from_status",
        "to_status",
        "changed_by",
        "note",
        "created_at",
    ]

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = [
        "tracking_code",
        "category",
        "agency",
        "status",
        "district",
        "created_at",
    ]
    list_filter = ["status", "agency", "category"]
    search_fields = ["tracking_code", "description"]
    readonly_fields = ["status", "agency"]
    inlines = [StatusHistoryInline]
