from django.contrib import admin

from .models import CollectionSchedule, ReportSchedule


@admin.register(CollectionSchedule)
class CollectionScheduleAdmin(admin.ModelAdmin):
    list_display = ["agency", "district", "weekday", "time_window", "active"]
    list_filter = ["active", "agency", "district", "weekday"]
    search_fields = ["district", "time_window", "notes"]


@admin.register(ReportSchedule)
class ReportScheduleAdmin(admin.ModelAdmin):
    list_display = ["report", "schedule"]
    search_fields = ["report__tracking_code", "schedule__district"]
