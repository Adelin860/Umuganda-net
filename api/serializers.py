from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from agencies.models import Agency, Category
from collection.models import CollectionSchedule
from reports.models import Report
from reports.services import (
    ALLOWED_TRANSITIONS,
    process_photo,
    report_item_data,
    submit_report,
    validate_coordinates,
)

from .errors import InvalidTransition


class AgencyUserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    short_name = serializers.CharField()
    name = serializers.CharField()
    status = serializers.CharField()


class UserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    role = serializers.SerializerMethodField()
    agency = serializers.SerializerMethodField()

    def get_role(self, obj):
        return "superadmin" if obj.is_superuser else "agency_staff"

    def get_agency(self, obj):
        profile = getattr(obj, "profile", None)
        if profile is None or profile.agency is None:
            return None
        return AgencyUserSerializer(profile.agency).data


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class PublicAgencySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    short_name = serializers.CharField()
    name = serializers.CharField()


class PublicCategoryAgencySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    short_name = serializers.CharField()


class PublicCategorySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    kind = serializers.CharField()
    agency = PublicCategoryAgencySerializer()


class AgencyRefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    short_name = serializers.CharField()


class CategoryRefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    kind = serializers.CharField()


class ReportItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    tracking_code = serializers.CharField()
    category = CategoryRefSerializer()
    status = serializers.CharField()
    status_label = serializers.SerializerMethodField()
    agency = AgencyRefSerializer(allow_null=True)
    district = serializers.CharField(allow_blank=True)
    location_text = serializers.CharField(allow_blank=True)
    description_excerpt = serializers.CharField()
    has_location = serializers.SerializerMethodField()
    description_excerpt = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    def get_status_label(self, obj):
        if isinstance(obj, dict):
            return obj["status_label"]
        return obj.get_status_display()

    def get_has_location(self, obj):
        if isinstance(obj, dict):
            return obj["has_location"]
        return obj.latitude is not None and obj.longitude is not None

    def get_description_excerpt(self, obj):
        if isinstance(obj, dict):
            return obj["description_excerpt"]
        from django.utils.html import strip_tags

        return strip_tags(obj.description)[:140]


class HistorySerializer(serializers.Serializer):
    from_status = serializers.CharField(allow_blank=True)
    to_status = serializers.CharField()
    note = serializers.CharField(allow_blank=True)
    changed_by = serializers.CharField(allow_null=True)
    created_at = serializers.DateTimeField()


class PublicHistorySerializer(serializers.Serializer):
    from_status = serializers.CharField(allow_blank=True)
    to_status = serializers.CharField()
    created_at = serializers.DateTimeField()
    note = serializers.CharField(allow_blank=True)


class SchedulePublicSerializer(serializers.Serializer):
    agency = PublicCategoryAgencySerializer()
    district = serializers.CharField()
    weekday = serializers.CharField()
    weekday_label = serializers.CharField()
    time_window = serializers.CharField()


class PublicScheduleListSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    agency = PublicCategoryAgencySerializer()
    district = serializers.CharField()
    weekday = serializers.CharField()
    weekday_label = serializers.SerializerMethodField()
    time_window = serializers.CharField()
    notes = serializers.CharField(allow_blank=True)

    def get_weekday_label(self, obj):
        return obj.get_weekday_display()


class ScheduleSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    agency = AgencyRefSerializer()
    district = serializers.CharField()
    weekday = serializers.CharField()
    weekday_label = serializers.CharField()
    time_window = serializers.CharField()
    notes = serializers.CharField(allow_blank=True)
    active = serializers.BooleanField()


class WorkflowStepSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()


class PublicReportDetailSerializer(serializers.Serializer):
    tracking_code = serializers.CharField()
    category = serializers.DictField()
    description = serializers.CharField()
    status = serializers.CharField()
    status_label = serializers.CharField()
    workflow = WorkflowStepSerializer(many=True)
    current_step_index = serializers.IntegerField()
    agency = serializers.DictField(allow_null=True)
    district = serializers.CharField(allow_blank=True)
    location_text = serializers.CharField(allow_blank=True)
    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        allow_null=True,
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        allow_null=True,
    )
    photo_url = serializers.CharField(allow_null=True)
    created_at = serializers.DateTimeField()
    resolved_at = serializers.DateTimeField(allow_null=True)
    history = PublicHistorySerializer(many=True)
    schedule = SchedulePublicSerializer(allow_null=True)


class ReportDetailSerializer(ReportItemSerializer):
    description = serializers.CharField()
    photo_url = serializers.CharField(allow_null=True)
    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        allow_null=True,
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        allow_null=True,
    )
    resolved_at = serializers.DateTimeField(allow_null=True)
    history = HistorySerializer(many=True)
    schedule = SchedulePublicSerializer(allow_null=True)
    next_statuses = WorkflowStepSerializer(many=True)
    requires_schedule = serializers.BooleanField()
    available_schedules = ScheduleSerializer(many=True)


class PublicReportCreateSerializer(serializers.Serializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.filter(agency__status="approved")
    )
    description = serializers.CharField()
    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        required=False,
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        required=False,
    )
    photo = serializers.ImageField(required=False, allow_null=True)
    location_text = serializers.CharField(required=False, allow_blank=True)
    district = serializers.CharField(required=False, allow_blank=True)
    reporter_name = serializers.CharField(required=False, allow_blank=True)
    reporter_phone = serializers.CharField(required=False, allow_blank=True)
    website = serializers.CharField(required=False, allow_blank=True, write_only=True)

    def validate_photo(self, value):
        return process_photo(value)

    def validate(self, attrs):
        latitude = attrs.get("latitude")
        longitude = attrs.get("longitude")
        if latitude is None or longitude is None:
            raise serializers.ValidationError(
                {"latitude": ["Latitude and longitude are required."]}
            )
        latitude, longitude = validate_coordinates(latitude, longitude)
        attrs["latitude"] = latitude
        attrs["longitude"] = longitude
        return attrs

    def create(self, validated_data):
        validated_data.pop("website", None)
        return submit_report(**validated_data)


class ReportStatusUpdateSerializer(serializers.Serializer):
    status = serializers.CharField()
    note = serializers.CharField(required=False, allow_blank=True)
    schedule_id = serializers.IntegerField(required=False)

    def validate_status(self, value):
        report = self.context["report"]
        allowed = ALLOWED_TRANSITIONS.get(report.status, [])
        if value not in allowed:
            raise InvalidTransition(
                f"Cannot change report from {report.status} to {value}."
            )
        return value

    def validate(self, attrs):
        if attrs.get("status") == "scheduled" and not attrs.get("schedule_id"):
            raise serializers.ValidationError(
                {"schedule_id": ["A schedule is required for scheduled reports."]}
            )
        return attrs


class ReportAssignSerializer(serializers.Serializer):
    agency_id = serializers.PrimaryKeyRelatedField(
        queryset=Agency.objects.filter(status="approved"),
        source="agency",
    )


class AgencyCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    short_name = serializers.CharField(max_length=20)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(required=False, allow_blank=True)


class AgencyPatchSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100, required=False)
    short_name = serializers.CharField(max_length=20, required=False)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(required=False, allow_blank=True)


class AgencyRejectSerializer(serializers.Serializer):
    reason = serializers.CharField(trim_whitespace=True)

    def validate_reason(self, value):
        if not value:
            raise serializers.ValidationError("A rejection reason is required.")
        return value


class AgencySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    short_name = serializers.CharField()
    email = serializers.CharField(allow_blank=True)
    phone = serializers.CharField(allow_blank=True)
    status = serializers.CharField()
    status_label = serializers.SerializerMethodField()
    approved_by = serializers.SerializerMethodField()
    approved_at = serializers.DateTimeField(allow_null=True)
    rejection_reason = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()
    categories_count = serializers.IntegerField()

    def get_status_label(self, obj):
        if isinstance(obj, dict):
            return obj["status_label"]
        return obj.get_status_display()

    def get_approved_by(self, obj):
        if isinstance(obj, dict):
            return obj["approved_by"]
        return obj.approved_by.username if obj.approved_by else None


class AgencyCategorySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    kind = serializers.CharField()
    description = serializers.CharField(allow_blank=True)


class AgencyDetailSerializer(AgencySerializer):
    categories = AgencyCategorySerializer(many=True)
    staff_count = serializers.IntegerField()


class ScheduleCreateSerializer(serializers.Serializer):
    agency_id = serializers.PrimaryKeyRelatedField(
        queryset=Agency.objects.filter(status="approved"),
        source="agency",
    )
    district = serializers.CharField(max_length=50)
    weekday = serializers.CharField()
    time_window = serializers.CharField(max_length=50)
    notes = serializers.CharField(required=False, allow_blank=True)
    active = serializers.BooleanField(required=False, default=True)


class AgencyScheduleCreateSerializer(serializers.Serializer):
    district = serializers.CharField(max_length=50)
    weekday = serializers.CharField()
    time_window = serializers.CharField(max_length=50)
    notes = serializers.CharField(required=False, allow_blank=True)
    active = serializers.BooleanField(required=False, default=True)


class SchedulePatchSerializer(serializers.Serializer):
    district = serializers.CharField(max_length=50, required=False)
    weekday = serializers.CharField(required=False)
    time_window = serializers.CharField(max_length=50, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    active = serializers.BooleanField(required=False)


def schedule_data(schedule):
    return {
        "id": schedule.pk,
        "agency": {
            "id": schedule.agency_id,
            "short_name": schedule.agency.short_name,
        },
        "district": schedule.district,
        "weekday": schedule.weekday,
        "weekday_label": schedule.get_weekday_display(),
        "time_window": schedule.time_window,
        "notes": schedule.notes,
        "active": schedule.active,
    }


def schedule_public_data(schedule):
    return {
        "agency": {
            "id": schedule.agency_id,
            "short_name": schedule.agency.short_name,
        },
        "district": schedule.district,
        "weekday": schedule.weekday,
        "weekday_label": schedule.get_weekday_display(),
        "time_window": schedule.time_window,
    }


def agency_data(agency):
    return {
        "id": agency.pk,
        "name": agency.name,
        "short_name": agency.short_name,
        "email": agency.email,
        "phone": agency.phone,
        "status": agency.status,
        "status_label": agency.get_status_display(),
        "approved_by": (
            agency.approved_by.username
            if agency.approved_by
            else None
        ),
        "approved_at": agency.approved_at,
        "rejection_reason": agency.rejection_reason,
        "created_at": agency.created_at,
        "categories_count": agency.categories.count(),
    }


def agency_detail_data(agency):
    data = agency_data(agency)
    data.update(
        {
            "categories": [
                {
                    "id": category.pk,
                    "name": category.name,
                    "kind": category.kind,
                    "description": category.description,
                }
                for category in agency.categories.all()
            ],
            "staff_count": agency.staff.count(),
        }
    )
    return data


def report_detail_data(report, request):
    item = report_item_data(report)
    item.update(
        {
            "description": report.description,
            "photo_url": (
                request.build_absolute_uri(report.photo.url)
                if report.photo
                else None
            ),
            "latitude": report.latitude,
            "longitude": report.longitude,
            "resolved_at": report.resolved_at,
            "history": [
                {
                    "from_status": history.from_status,
                    "to_status": history.to_status,
                    "note": history.note,
                    "changed_by": (
                        history.changed_by.username
                        if history.changed_by
                        else None
                    ),
                    "created_at": history.created_at,
                }
                for history in report.history.select_related(
                    "changed_by"
                ).all()
            ],
            "schedule": None,
            "next_statuses": [],
            "requires_schedule": False,
            "available_schedules": [],
        }
    )

    report_schedule = getattr(report, "report_schedule", None)
    if report_schedule:
        item["schedule"] = schedule_public_data(report_schedule.schedule)

    next_statuses = ALLOWED_TRANSITIONS.get(report.status, [])
    status_labels = dict(Report.STATUS_CHOICES)
    item["next_statuses"] = [
        {"value": value, "label": status_labels[value]}
        for value in next_statuses
    ]
    item["requires_schedule"] = "scheduled" in next_statuses
    if item["requires_schedule"]:
        item["available_schedules"] = [
            schedule_data(schedule)
            for schedule in CollectionSchedule.objects.filter(
                agency=report.agency,
                district=report.district,
                active=True,
            )
        ]
    return item


def public_report_detail_data(report, request):
    status_labels = dict(Report.STATUS_CHOICES)
    workflow_values = (
        ["submitted", "verified", "dispatched", "resolved"]
        if report.category.kind == "infrastructure"
        else ["submitted", "verified", "scheduled", "collected"]
    )
    workflow = [
        {"value": value, "label": status_labels[value]}
        for value in workflow_values
    ]
    current_step_index = (
        workflow_values.index(report.status)
        if report.status in workflow_values
        else -1
    )
    report_schedule = getattr(report, "report_schedule", None)
    return {
        "tracking_code": report.tracking_code,
        "category": {
            "name": report.category.name,
            "kind": report.category.kind,
        },
        "description": report.description,
        "status": report.status,
        "status_label": report.get_status_display(),
        "workflow": workflow,
        "current_step_index": current_step_index,
        "agency": (
            {
                "short_name": report.agency.short_name,
                "name": report.agency.name,
            }
            if report.agency
            else None
        ),
        "district": report.district,
        "location_text": report.location_text,
        "latitude": report.latitude,
        "longitude": report.longitude,
        "photo_url": (
            request.build_absolute_uri(report.photo.url)
            if report.photo
            else None
        ),
        "created_at": report.created_at,
        "resolved_at": report.resolved_at,
        "history": [
            {
                "from_status": history.from_status,
                "to_status": history.to_status,
                "created_at": history.created_at,
                "note": history.note,
            }
            for history in report.history.all()
        ],
        "schedule": (
            schedule_public_data(report_schedule.schedule)
            if report_schedule
            else None
        ),
    }
