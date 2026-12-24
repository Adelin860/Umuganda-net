from datetime import datetime, timedelta
from types import SimpleNamespace

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q
from django.utils import timezone

from agencies.models import Agency, Category
from reports.models import Report
from reports.services import report_item_data


def dashboard_data():
    open_statuses = ["submitted", "verified", "dispatched", "scheduled"]
    resolved_statuses = ["resolved", "collected"]

    agency_rows = Agency.objects.annotate(
        total_reports=Count("reports"),
        open_reports=Count(
            "reports",
            filter=Q(reports__status__in=open_statuses),
        ),
        resolved_reports=Count(
            "reports",
            filter=Q(reports__status__in=resolved_statuses),
        ),
        avg_response=Avg(
            ExpressionWrapper(
                F("reports__resolved_at") - F("reports__created_at"),
                output_field=DurationField(),
            ),
            filter=Q(reports__resolved_at__isnull=False),
        ),
    ).order_by("short_name")

    agency_rows = [
        SimpleNamespace(
            short_name=agency.short_name,
            total_reports=agency.total_reports,
            open_reports=agency.open_reports,
            resolved_reports=agency.resolved_reports,
            avg_response_hours=(
                round(agency.avg_response.total_seconds() / 3600, 1)
                if agency.avg_response
                else None
            ),
        )
        for agency in agency_rows
    ]

    district_rows = list(
        Report.objects.values("district").annotate(
            total=Count("id"),
            submitted=Count("id", filter=Q(status="submitted")),
            verified=Count("id", filter=Q(status="verified")),
            dispatched=Count("id", filter=Q(status="dispatched")),
            scheduled=Count("id", filter=Q(status="scheduled")),
            resolved=Count("id", filter=Q(status="resolved")),
            collected=Count("id", filter=Q(status="collected")),
        ).order_by("district")
    )

    open_reports = Report.objects.filter(
        status__in=open_statuses,
        latitude__isnull=False,
        longitude__isnull=False,
    ).select_related("category")
    map_reports = [
        {
            "code": report.tracking_code,
            "category": report.category.name,
            "status": report.get_status_display(),
            "lat": float(report.latitude),
            "lng": float(report.longitude),
        }
        for report in open_reports
    ]

    return {
        "pending": Agency.objects.filter(status="pending").count(),
        "approved": Agency.objects.filter(status="approved").count(),
        "suspended": Agency.objects.filter(status="suspended").count(),
        "categories": Category.objects.count(),
        "recent_agencies": [
            {
                "name": agency.name,
                "status": agency.status,
                "created_at": agency.created_at,
                "get_status_display": agency.get_status_display(),
            }
            for agency in Agency.objects.order_by("-created_at")[:5]
        ],
        "unassigned": Report.objects.filter(agency__isnull=True).count(),
        "report_status_counts": {
            status: Report.objects.filter(status=status).count()
            for status, _label in Report.STATUS_CHOICES
        },
        "total_reports": Report.objects.count(),
        "open_reports": Report.objects.filter(status__in=open_statuses).count(),
        "resolved_reports": Report.objects.filter(
            status__in=resolved_statuses
        ).count(),
        "agency_rows": agency_rows,
        "district_rows": district_rows,
        "map_reports": map_reports,
    }


def admin_summary(range_value="30d"):
    range_days = {"7d": 7, "30d": 30, "90d": 90}.get(range_value, 30)
    range_label = (
        range_value if range_value in {"7d", "30d", "90d"} else "30d"
    )
    start = timezone.now() - timedelta(days=range_days)
    reports = Report.objects.filter(created_at__gte=start)
    open_statuses = ["submitted", "verified", "dispatched", "scheduled"]
    resolved_statuses = ["resolved", "collected"]

    by_status = {
        status: reports.filter(status=status).count()
        for status, _label in Report.STATUS_CHOICES
    }

    by_agency = []
    for agency in Agency.objects.order_by("short_name"):
        agency_reports = reports.filter(agency=agency)
        durations = [
            (report.resolved_at - report.created_at).total_seconds() / 3600
            for report in agency_reports.filter(resolved_at__isnull=False)
        ]
        by_agency.append(
            {
                "agency_id": agency.pk,
                "short_name": agency.short_name,
                "total": agency_reports.count(),
                "open": agency_reports.filter(
                    status__in=open_statuses
                ).count(),
                "resolved": agency_reports.filter(
                    status__in=resolved_statuses
                ).count(),
                "avg_response_hours": (
                    round(sum(durations) / len(durations), 2)
                    if durations
                    else None
                ),
            }
        )

    by_district = []
    for district in reports.values_list("district", flat=True).distinct().order_by(
        "district"
    ):
        district_reports = reports.filter(district=district)
        by_district.append(
            {
                "district": district,
                "total": district_reports.count(),
                "open": district_reports.filter(
                    status__in=open_statuses
                ).count(),
                "resolved": district_reports.filter(
                    status__in=resolved_statuses
                ).count(),
            }
        )

    trend = []
    for offset in range(range_days):
        day = (timezone.now() - timedelta(days=range_days - 1 - offset)).date()
        next_day = day + timedelta(days=1)
        day_start = timezone.make_aware(
            datetime.combine(day, datetime.min.time())
        )
        day_end = timezone.make_aware(
            datetime.combine(next_day, datetime.min.time())
        )
        trend.append(
            {
                "date": day.isoformat(),
                "created": reports.filter(
                    created_at__gte=day_start,
                    created_at__lt=day_end,
                ).count(),
                "closed": reports.filter(
                    resolved_at__gte=day_start,
                    resolved_at__lt=day_end,
                ).count(),
            }
        )

    return {
        "range": range_label,
        "totals": {
            "total": reports.count(),
            "open": reports.filter(status__in=open_statuses).count(),
            "resolved": reports.filter(status__in=resolved_statuses).count(),
            "unassigned": reports.filter(agency__isnull=True).count(),
        },
        "by_status": by_status,
        "by_agency": by_agency,
        "by_district": by_district,
        "trend": trend,
        "recent_reports": [
            report_item_data(report)
            for report in reports.select_related("category", "agency").order_by(
                "-created_at"
            )[:5]
        ],
    }
