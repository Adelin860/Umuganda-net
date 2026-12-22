from django.db import models


class CollectionSchedule(models.Model):
    WEEKDAY_CHOICES = [
        ("mon", "Monday"),
        ("tue", "Tuesday"),
        ("wed", "Wednesday"),
        ("thu", "Thursday"),
        ("fri", "Friday"),
        ("sat", "Saturday"),
        ("sun", "Sunday"),
    ]

    agency = models.ForeignKey(
        "agencies.Agency",
        on_delete=models.PROTECT,
        related_name="collection_schedules",
    )
    district = models.CharField(max_length=50)
    weekday = models.CharField(max_length=3, choices=WEEKDAY_CHOICES)
    time_window = models.CharField(max_length=50)
    notes = models.TextField(blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["district", "weekday", "time_window"]

    def __str__(self):
        return f"{self.agency.short_name} · {self.district} · {self.get_weekday_display()} {self.time_window}"


class ReportSchedule(models.Model):
    report = models.OneToOneField(
        "reports.Report",
        on_delete=models.CASCADE,
        related_name="report_schedule",
    )
    schedule = models.ForeignKey(
        CollectionSchedule,
        on_delete=models.PROTECT,
        related_name="report_links",
    )

    def __str__(self):
        return f"{self.report.tracking_code} -> {self.schedule}"
