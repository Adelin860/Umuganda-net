from django.contrib import messages
from django.core.paginator import Paginator
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import agency_staff_required
from collection.services import schedule_waste_report
from reports.models import Report
from reports.services import ALLOWED_TRANSITIONS, change_status

from .forms import ScheduleStatusForm
from .services import portal_dashboard_data

# Paginator splits report queues into pages.
# get_object_or_404 returns a 404 for a missing or foreign report.
# require_POST rejects GET requests to status changes.


@agency_staff_required
def home(request):
    # getattr allows a superuser without a Profile to open the portal.
    profile = getattr(request.user, "profile", None)
    agency = profile.agency if profile else None
    range_key = request.GET.get("range", "7d")
    period = request.GET.get("period", "week")
    context = portal_dashboard_data(agency, range_key, period)
    return render(request, "portal/home.html", context)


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
