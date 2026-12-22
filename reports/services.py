import random
import string

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from accounts.services import login_block_reason

from .models import Report, StatusHistory

# ValidationError and PermissionDenied provide clear service-layer failures.

ALLOWED_TRANSITIONS = {
    "submitted": ["verified"],
    "verified": ["dispatched", "scheduled"],
    "dispatched": ["resolved"],
    "scheduled": ["collected"],
}


def generate_tracking_code():
    characters = string.ascii_uppercase + string.digits
    while True:
        code = "UMG-" + "".join(random.choice(characters) for _ in range(8))
        if not Report.objects.filter(tracking_code=code).exists():
            return code


def route_report(report):
    agency = report.category.agency
    report.agency = agency if agency.status == "approved" else None
    report.save(update_fields=["agency"])
    return report.agency


def submit_report(**data):
    report = Report.objects.create(
        tracking_code=generate_tracking_code(),
        **data,
    )
    route_report(report)
    StatusHistory.objects.create(
        report=report,
        from_status="",
        to_status="submitted",
    )
    return report


def change_status(report, new_status, user, note="", schedule=None):
    allowed = ALLOWED_TRANSITIONS.get(report.status, [])
    if new_status not in allowed:
        raise ValidationError(
            f"Cannot change report from {report.status} to {new_status}."
        )

    if not user.is_superuser:
        reason = login_block_reason(user)
        # getattr avoids crashing for a user with no Profile.
        profile = getattr(user, "profile", None)
        if reason or profile is None or profile.agency_id != report.agency_id:
            raise PermissionDenied(
                "Agency staff can change only their own agency's reports."
            )

    if new_status == "dispatched" and report.category.kind != "infrastructure":
        raise ValidationError("Only infrastructure reports can be dispatched.")
    if new_status == "scheduled" and report.category.kind != "waste":
        raise ValidationError("Only waste reports can be scheduled.")
    if new_status == "scheduled":
        if schedule is None:
            raise ValidationError("A collection schedule is required.")
        if schedule.agency_id != report.agency_id:
            raise ValidationError("The schedule must belong to the report's agency.")
        if schedule.district != report.district:
            raise ValidationError("The schedule must match the report's district.")

    old_status = report.status
    report.status = new_status
    if new_status in {"resolved", "collected"}:
        # timezone.now records the completion time.
        report.resolved_at = timezone.now()
    report.save()

    StatusHistory.objects.create(
        report=report,
        from_status=old_status,
        to_status=new_status,
        changed_by=user,
        note=note,
    )
    return report


def assign_agency(report, agency, user):
    if not user.is_superuser:
        raise PermissionDenied("Only a superuser can assign agencies.")
    if agency.status != "approved":
        raise ValidationError("Only approved agencies can be assigned.")

    report.agency = agency
    report.save(update_fields=["agency"])
    return report


def route_waiting_reports(agency, user):
    if not user.is_superuser:
        raise PermissionDenied("Only a superuser can route waiting reports.")
    if agency.status != "approved":
        raise ValidationError("Only approved agencies can receive waiting reports.")

    waiting = Report.objects.filter(
        agency__isnull=True,
        category__agency=agency,
    )
    count = waiting.update(agency=agency)
    return count