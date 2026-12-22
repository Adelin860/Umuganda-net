from django.contrib import messages
from datetime import datetime, timedelta
from django.core.paginator import Paginator
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import agency_staff_required
from collection.services import schedule_waste_report
from reports.models import Report
from reports.services import ALLOWED_TRANSITIONS, change_status

from .forms import ScheduleStatusForm

# Paginator splits report queues into pages.
# get_object_or_404 returns a 404 for a missing or foreign report.
# require_POST rejects GET requests to status changes.


def _period_delta(reports, start, end):
    current = reports.filter(created_at__gte=start, created_at__lt=end).count()
    previous_start = start - (end - start)
    previous = reports.filter(
        created_at__gte=previous_start,
        created_at__lt=start,
    ).count()
    return current, current - previous


def _volume_bars(reports, period):
    now = timezone.now()
    bars = []
    if period == "month":
        periods = []
        month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        for offset in range(11, -1, -1):
            total_month = month.year * 12 + month.month - 1 - offset
            year, month_number = divmod(total_month, 12)
            month_start = month.replace(year=year, month=month_number + 1)
            next_month = (
                month_start.replace(year=month_start.year + 1, month=1)
                if month_start.month == 12
                else month_start.replace(month=month_start.month + 1)
            )
            periods.append((month_start, next_month, month_start.strftime("%b")))
    else:
        periods = []
        for offset in range(6, -1, -1):
            day = (now - timedelta(days=offset)).date()
            start = timezone.make_aware(
                datetime.combine(day, datetime.min.time())
            )
            end = start + timedelta(days=1)
            periods.append((start, end, day.strftime("%a")))

    values = [
        reports.filter(created_at__gte=start, created_at__lt=end).count()
        for start, end, _label in periods
    ]
    maximum = max(values) if values else 0
    chart_max = maximum or 1
    chart_width = 720
    chart_bottom = 180
    chart_height = 138
    if period == "month":
        bar_width = 34
        gap = 18
    else:
        bar_width = 52
        gap = 40
    total_width = len(values) * bar_width + (len(values) - 1) * gap
    start_x = (chart_width - total_width) / 2

    for index, (value, period_data) in enumerate(zip(values, periods)):
        height = round(value / chart_max * chart_height)
        x = round(start_x + index * (bar_width + gap), 1)
        bars.append(
            {
                "x": x,
                "y": chart_bottom - height,
                "height": height,
                "width": bar_width,
                "label_x": round(x + bar_width / 2, 1),
                "value_y": chart_bottom - height - 8,
                "value": value,
                "label": period_data[2],
                "is_latest": index == len(values) - 1,
            }
        )

    return bars, values[-1] if values else 0


def _backlog_trend(reports):
    now = timezone.now()
    values = []
    for offset in range(6, -1, -1):
        day = (now - timedelta(days=offset)).date()
        end = timezone.make_aware(
            datetime.combine(day + timedelta(days=1), datetime.min.time())
        )
        count = 0
        for report in reports.filter(created_at__lt=end):
            history = report.history.filter(created_at__lt=end).order_by("-created_at").first()
            status = history.to_status if history else "submitted"
            if status not in {"resolved", "collected"}:
                count += 1
        values.append(count)

    maximum = max(values) if values else 0
    chart_max = maximum or 1
    points = []
    for index, value in enumerate(values):
        x = 10 + index * (340 / 6)
        y = 150 - value / chart_max * 120
        points.append((round(x, 1), round(y, 1)))

    line = ""
    for index, point in enumerate(points):
        if index == 0:
            line = f"M {point[0]} {point[1]}"
        else:
            previous = points[index - 1]
            middle = (previous[0] + point[0]) / 2
            line += (
                f" C {middle} {previous[1]}, "
                f"{middle} {point[1]}, {point[0]} {point[1]}"
            )
    area = f"{line} L {points[-1][0]} 170 L {points[0][0]} 170 Z"
    return values, line, area


@agency_staff_required
def home(request):
    # getattr allows a superuser without a Profile to open the portal.
    profile = getattr(request.user, "profile", None)
    agency = profile.agency if profile else None
    categories = agency.categories.all() if agency else []
    reports = Report.objects.filter(agency=agency) if agency else Report.objects.none()
    open_statuses = ["submitted", "verified", "dispatched", "scheduled"]
    resolved_statuses = ["resolved", "collected"]
    # filter() limits map data to open reports.
    open_reports = reports.filter(status__in=open_statuses)
    range_key = request.GET.get("range", "7d")
    if range_key not in {"7d", "30d"}:
        range_key = "7d"
    range_days = 7 if range_key == "7d" else 30
    range_start = timezone.now() - timedelta(days=range_days)
    range_end = timezone.now()

    total_current, total_delta = _period_delta(
        reports,
        range_start,
        range_end,
    )
    open_current, open_delta = _period_delta(
        reports.filter(status__in=open_statuses),
        range_start,
        range_end,
    )
    resolved_current, resolved_delta = _period_delta(
        reports.filter(status__in=resolved_statuses),
        range_start,
        range_end,
    )

    period = request.GET.get("period", "week")
    if period not in {"week", "month"}:
        period = "week"
    volume_bars, latest_volume = _volume_bars(reports, period)
    trend_values, trend_line, trend_area = _backlog_trend(reports)
    priority_count = reports.filter(status="submitted").count()
    recent_reports = reports.select_related("category", "agency").order_by(
        "-created_at"
    )[:5]
    map_reports = [
        {
            "code": report.tracking_code,
            "category": report.category.name,
            "status": report.get_status_display(),
            "lat": float(report.latitude),
            "lng": float(report.longitude),
        }
        # select_related loads category data with the report query.
        for report in open_reports.filter(
            latitude__isnull=False,
            longitude__isnull=False,
        ).select_related("category")
    ]

    return render(
        request,
        "portal/home.html",
        {
            "agency": agency,
            "categories": categories,
            "total_reports": total_current,
            "total_delta": total_delta,
            "open_count": open_current,
            "open_delta": open_delta,
            "resolved_count": resolved_current,
            "resolved_delta": resolved_delta,
            "unassigned_count": 0,
            "map_reports": map_reports,
            "selected_range": range_key,
            "range_label": "Last 7 days" if range_key == "7d" else "Last 30 days",
            "selected_period": period,
            "volume_bars": volume_bars,
            "latest_volume": latest_volume,
            "volume_text": (
                f"{latest_volume} reports in the latest "
                f"{'month' if period == 'month' else 'day'}"
            ),
            "priority_count": priority_count,
            "trend_values": trend_values,
            "trend_line": trend_line,
            "trend_area": trend_area,
            "trend_text": "Open report backlog over the last seven days",
            "recent_reports": recent_reports,
            "trend_start_label": (timezone.now() - timedelta(days=6)).strftime("%b %d"),
            "trend_end_label": timezone.now().strftime("%b %d"),
        },
    )


@agency_staff_required
def report_list(request):
    profile = getattr(request.user, "profile", None)
    agency = profile.agency if profile else None
    reports = Report.objects.filter(agency=agency) if agency else Report.objects.none()

    status = request.GET.get("status")
    category = request.GET.get("category")
    if status in dict(Report.STATUS_CHOICES):
        reports = reports.filter(status=status)
    if category:
        reports = reports.filter(category_id=category)

    reports = reports.select_related("category", "agency").order_by("-created_at")
    paginator = Paginator(reports, 20)
    page = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "portal/report_list.html",
        {
            "agency": agency,
            "page": page,
            "categories": agency.categories.all() if agency else [],
            "report_status_choices": Report.STATUS_CHOICES,
            "selected_status": status,
            "selected_category": category,
        },
    )


@agency_staff_required
def report_detail(request, pk):
    profile = getattr(request.user, "profile", None)
    agency = profile.agency if profile else None
    report = get_object_or_404(
        Report.objects.select_related("category", "agency"),
        pk=pk,
        agency=agency,
    )
    return render(
        request,
        "portal/report_detail.html",
        {
            "report": report,
            "history": report.history.all(),
            "status_form": ScheduleStatusForm(report=report),
            "valid_statuses": ALLOWED_TRANSITIONS.get(report.status, []),
        },
    )


@agency_staff_required
@require_POST
def report_status(request, pk):
    profile = getattr(request.user, "profile", None)
    agency = profile.agency if profile else None
    report = get_object_or_404(Report, pk=pk, agency=agency)
    form = ScheduleStatusForm(request.POST, report=report)
    if form.is_valid():
        try:
            if form.cleaned_data["status"] == "scheduled":
                schedule_waste_report(
                    report,
                    form.cleaned_data["schedule"],
                    request.user,
                )
            else:
                change_status(
                    report,
                    form.cleaned_data["status"],
                    request.user,
                    form.cleaned_data["note"],
                )
            messages.success(request, "Report status updated.")
        except ValidationError as error:
            messages.error(request, "; ".join(error.messages))
    else:
        messages.error(request, "Choose a valid next status.")

    return redirect("portal:report_detail", pk=report.pk)
