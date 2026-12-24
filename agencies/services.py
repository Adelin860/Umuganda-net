from django.core.exceptions import PermissionDenied
from django.utils import timezone


def approve_agency(agency, user):
    if not user.is_superuser:
        raise PermissionDenied("Only the main admin can approve agencies.")
    agency.status = "approved"
    agency.approved_by = user
    agency.approved_at = timezone.now()
    agency.rejection_reason = ""
    agency.save()


def reject_agency(agency, user, reason=""):
    if not user.is_superuser:
        raise PermissionDenied("Only the main admin can reject agencies.")
    agency.status = "rejected"
    agency.approved_by = None
    agency.approved_at = None
    agency.rejection_reason = reason
    agency.save()


def suspend_agency(agency, user):
    if not user.is_superuser:
        raise PermissionDenied("Only the main admin can suspend agencies.")
    agency.status = "suspended"
    agency.save()


def public_agencies():
    from .models import Agency

    return [
        {
            "id": agency.pk,
            "short_name": agency.short_name,
            "name": agency.name,
        }
        for agency in Agency.objects.filter(status="approved").order_by(
            "short_name"
        )
    ]


def public_categories():
    from .models import Category

    return [
        {
            "id": category.pk,
            "name": category.name,
            "kind": category.kind,
            "agency": {
                "id": category.agency_id,
                "short_name": category.agency.short_name,
            },
        }
        for category in Category.objects.filter(
            agency__status="approved"
        ).select_related("agency").order_by("kind", "name")
    ]