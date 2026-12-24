from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import superadmin_required
from agencies.models import Agency, Category
from collection.models import CollectionSchedule
from collection.services import schedule_waste_report
from reports.models import Report
from reports.services import (
    ALLOWED_TRANSITIONS,
    assign_agency,
    change_status,
    route_waiting_reports,
)

from reports.forms import StatusForm
from .services import dashboard_data

# Paginator divides report lists into pages.
# get_object_or_404 returns a 404 for missing reports.
# require_POST rejects GET requests to state changes.


@superadmin_required
def home(request):
    context = dashboard_data()
    return render(request, 'dashboard/home.html', context)


@superadmin_required
def report_list(request):
    reports = Report.objects.select_related("category", "agency").order_by("-created_at")

    status = request.GET.get("status")
    agency_id = request.GET.get("agency")
    category_id = request.GET.get("category")
    district = request.GET.get("district")
    unassigned = request.GET.get("unassigned")

    if status in dict(Report.STATUS_CHOICES):
        reports = reports.filter(status=status)
    if agency_id:
        reports = reports.filter(agency_id=agency_id)
    if category_id:
        reports = reports.filter(category_id=category_id)
    if district:
        reports = reports.filter(district__icontains=district)
    if unassigned:
        reports = reports.filter(agency__isnull=True)

    paginator = Paginator(reports, 20)
    page = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "dashboard/report_list.html",
        {
            "page": page,
            "agencies": Agency.objects.filter(status="approved"),
            "categories": Category.objects.all(),
            "status_choices": Report.STATUS_CHOICES,
            "selected_status": status,
            "selected_agency": agency_id,
            "selected_category": category_id,
            "district": district,
            "unassigned": unassigned,
        },
    )


@superadmin_required
def report_detail(request, pk):
    report = get_object_or_404(
        Report.objects.select_related("category", "agency"),
        pk=pk,
    )
    return render(
        request,
        "dashboard/report_detail.html",
        {
            "report": report,
            "history": report.history.all(),
            "status_form": StatusForm(
                report=report,
                schedule_queryset=(
                    CollectionSchedule.objects.filter(
                        agency=report.agency,
                        district=report.district,
                        active=True,
                    )
                    if report.category.kind == "waste"
                    else None
                ),
            ),
            "approved_agencies": Agency.objects.filter(status="approved"),
            "valid_statuses": ALLOWED_TRANSITIONS.get(report.status, []),
        },
    )


@superadmin_required
@require_POST
def report_status(request, pk):
    report = get_object_or_404(Report, pk=pk)
    form = StatusForm(
        request.POST,
        report=report,
        schedule_queryset=(
            CollectionSchedule.objects.filter(
                agency=report.agency,
                district=report.district,
                active=True,
            )
            if report.category.kind == "waste"
            else None
        ),
    )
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
    return redirect("dashboard:report_detail", pk=report.pk)


@superadmin_required
@require_POST
def report_assign(request, pk):
    report = get_object_or_404(Report, pk=pk)
    agency = get_object_or_404(
        Agency,
        pk=request.POST.get("agency"),
        status="approved",
    )
    try:
        assign_agency(report, agency, request.user)
        messages.success(request, "Agency assigned.")
    except ValidationError as error:
        messages.error(request, "; ".join(error.messages))
    return redirect("dashboard:report_detail", pk=report.pk)


@superadmin_required
@require_POST
def route_waiting(request, agency_pk):
    agency = get_object_or_404(Agency, pk=agency_pk)
    try:
        count = route_waiting_reports(agency, request.user)
        messages.success(request, f"Routed {count} waiting report(s).")
    except ValidationError as error:
        messages.error(request, "; ".join(error.messages))
    return redirect(
        "dashboard:report_list",
    )