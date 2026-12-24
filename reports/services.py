import random
import string
from decimal import Decimal, InvalidOperation
from io import BytesIO
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.html import strip_tags
from PIL import Image, ImageOps, UnidentifiedImageError

from accounts.services import login_block_reason

from .models import Report, StatusHistory

# ValidationError and PermissionDenied provide clear service-layer failures.

ALLOWED_TRANSITIONS = {
    "submitted": ["verified"],
    "verified": ["dispatched", "scheduled"],
    "dispatched": ["resolved"],
    "scheduled": ["collected"],
}


def validate_coordinates(latitude, longitude):
    if latitude in (None, "") and longitude in (None, ""):
        return None, None
    if latitude in (None, "") or longitude in (None, ""):
        raise ValidationError(
            "Both latitude and longitude are required."
        )

    try:
        latitude = Decimal(str(latitude))
        longitude = Decimal(str(longitude))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(
            "Latitude and longitude must be valid numbers."
        )

    if latitude < Decimal("-90") or latitude > Decimal("90"):
        raise ValidationError(
            "Latitude must be between -90 and 90."
        )
    if longitude < Decimal("-180") or longitude > Decimal("180"):
        raise ValidationError(
            "Longitude must be between -180 and 180."
        )
    if not (
        Decimal("-2.85") <= latitude <= Decimal("-1.04")
        and Decimal("28.85") <= longitude <= Decimal("30.91")
    ):
        raise ValidationError("Location must be inside Rwanda.")

    return (
        latitude.quantize(Decimal("0.000001")),
        longitude.quantize(Decimal("0.000001")),
    )


def process_photo(uploaded_file):
    if uploaded_file is None:
        return None
    if uploaded_file.size > 5 * 1024 * 1024:
        raise ValidationError("Photo must be 5 MB or less.")

    try:
        # Pillow verifies the real format before re-encoding the photo.
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image.verify()
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValidationError(
                    "Upload a valid JPEG, PNG, or WebP image."
                )

        # EXIF transpose and RGB conversion remove hidden GPS metadata.
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image = ImageOps.exif_transpose(image)
            image = image.convert("RGB")
            image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            output = BytesIO()
            image.save(output, format="JPEG", quality=85)
    except (UnidentifiedImageError, OSError, ValueError, TypeError):
        raise ValidationError(
            "Upload a valid JPEG, PNG, or WebP image."
        )

    return ContentFile(
        output.getvalue(),
        name=f"{uuid4()}.jpg",
    )


def generate_tracking_code():
    characters = string.ascii_uppercase + string.digits
    while True:
        code = "UMG-" + "".join(random.choice(characters) for _ in range(8))
        if not Report.objects.filter(tracking_code=code).exists():
            return code


def report_item_data(report):
    return {
        "id": report.pk,
        "tracking_code": report.tracking_code,
        "category": {
            "id": report.category_id,
            "name": report.category.name,
            "kind": report.category.kind,
        },
        "status": report.status,
        "status_label": report.get_status_display(),
        "agency": (
            {
                "id": report.agency_id,
                "short_name": report.agency.short_name,
            }
            if report.agency_id
            else None
        ),
        "district": report.district,
        "location_text": report.location_text,
        "description_excerpt": strip_tags(report.description)[:140],
        "has_location": (
            report.latitude is not None and report.longitude is not None
        ),
        "created_at": report.created_at,
        "updated_at": report.updated_at,
    }


def public_stats():
    from agencies.models import Agency, Category

    latest = Report.objects.select_related("category", "agency").order_by(
        "-created_at"
    ).first()
    return {
        "reports_total": Report.objects.count(),
        "reports_resolved": Report.objects.filter(
            status__in=["resolved", "collected"]
        ).count(),
        "agencies": Agency.objects.filter(status="approved").count(),
        "categories": Category.objects.filter(
            agency__status="approved"
        ).count(),
        "latest_report": (
            {
                "category": latest.category.name,
                "kind": latest.category.kind,
                "status": latest.status,
                "district": latest.district,
                "created_at": latest.created_at,
            }
            if latest
            else None
        ),
    }


def geojson_for_reports(queryset, bbox=None):
    open_statuses = ["submitted", "verified", "dispatched", "scheduled"]
    queryset = queryset.filter(status__in=open_statuses)
    without_location = queryset.filter(
        Q(latitude__isnull=True) | Q(longitude__isnull=True)
    ).count()
    queryset = queryset.filter(
        latitude__isnull=False,
        longitude__isnull=False,
    )

    if bbox:
        try:
            parts = [float(value) for value in bbox.split(",")]
        except (AttributeError, TypeError, ValueError):
            parts = []
        if len(parts) != 4:
            raise ValidationError(
                "bbox must be minLng,minLat,maxLng,maxLat."
            )
        min_lng, min_lat, max_lng, max_lat = parts
        if (
            min_lng > max_lng
            or min_lat > max_lat
            or min_lng < -180
            or max_lng > 180
            or min_lat < -90
            or max_lat > 90
        ):
            raise ValidationError(
                "bbox must contain valid coordinate ranges."
            )
        queryset = queryset.filter(
            longitude__gte=min_lng,
            longitude__lte=max_lng,
            latitude__gte=min_lat,
            latitude__lte=max_lat,
        )

    count = queryset.count()
    truncated = count > 2000
    features = []
    for report in queryset.select_related("category", "agency").order_by(
        "-created_at"
    )[:2000]:
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [
                        float(report.longitude),
                        float(report.latitude),
                    ],
                },
                "properties": {
                    "id": report.pk,
                    "tracking_code": report.tracking_code,
                    "category": report.category.name,
                    "kind": report.category.kind,
                    "status": report.status,
                    "status_label": report.get_status_display(),
                    "agency": (
                        report.agency.short_name
                        if report.agency
                        else None
                    ),
                    "created_at": report.created_at,
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "features": features,
        "without_location": without_location,
        "truncated": truncated,
    }


def route_report(report):
    agency = report.category.agency
    report.agency = agency if agency.status == "approved" else None
    report.save(update_fields=["agency"])
    return report.agency


# transaction.atomic rolls back a report if history creation fails.
@transaction.atomic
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


# transaction.atomic keeps status and history updates together.
@transaction.atomic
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