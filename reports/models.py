from django.conf import settings
from django.db import models


class Report(models.Model):
    STATUS_CHOICES = [
        ("submitted", "Submitted"),
        ("verified", "Verified"),
        ("dispatched", "Dispatched"),
        ("scheduled", "Scheduled"),
        ("resolved", "Resolved"),
        ("collected", "Collected"),
    ]

    tracking_code = models.CharField(max_length=20, unique=True)
    category = models.ForeignKey(
        "agencies.Category",
        on_delete=models.PROTECT,
        related_name="reports",
    )
    description = models.TextField()
    # ImageField stores uploaded report photos.
    photo = models.ImageField(upload_to="reports/%Y/%m/", blank=True)
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )
    location_text = models.CharField(max_length=200, blank=True)
    district = models.CharField(max_length=50, blank=True)
    reporter_name = models.CharField(max_length=100, blank=True)
    reporter_phone = models.CharField(max_length=20, blank=True)
    agency = models.ForeignKey(
        "agencies.Agency",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reports",
    )
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default="submitted",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.tracking_code

    @property
    def is_open(self):
        return self.status not in {"resolved", "collected"}


class StatusHistory(models.Model):
    report = models.ForeignKey(
        Report,
        on_delete=models.CASCADE,
        related_name="history",
    )
    from_status = models.CharField(max_length=10, blank=True)
    to_status = models.CharField(max_length=10)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="report_status_changes",
    )
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.report.tracking_code}: {self.from_status} -> {self.to_status}"
