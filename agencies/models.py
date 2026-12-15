from django.conf import settings
from django.db import models


class Agency(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending approval"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("suspended", "Suspended"),
    ]

    name = models.CharField(max_length=100)
    short_name = models.CharField(max_length=20, unique=True)  # WASAC, REG...
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True)

    # approval workflow
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="approved_agencies",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "agencies"
        ordering = ["short_name"]

    def __str__(self):
        return self.short_name

    @property
    def is_approved(self):
        return self.status == "approved"


class Category(models.Model):
    KIND_CHOICES = [
        ("infrastructure", "Infrastructure"),
        ("waste", "Waste / Cleanliness"),
    ]

    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    agency = models.ForeignKey(
        Agency, on_delete=models.PROTECT, related_name="categories",
        limit_choices_to={"status": "approved"},   # NEW
    )
    description = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} → {self.agency}"