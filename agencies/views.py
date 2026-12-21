from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import superadmin_required
from agencies.models import Agency
from agencies.services import approve_agency, reject_agency, suspend_agency

from .forms import AgencyForm

# messages provides success/error feedback after redirects.
# get_object_or_404 returns a 404 for a missing agency.
# require_POST rejects GET requests with 405.
# superadmin_required redirects anonymous users and denies non-superusers.


@superadmin_required
def agency_list(request):
    status = request.GET.get("status", "")
    valid_statuses = {choice[0] for choice in Agency.STATUS_CHOICES}
    if status not in valid_statuses:
        status = ""

    agencies = Agency.objects.annotate(category_count=Count("categories"))
    if status:
        # filter() narrows the agency query to the selected status.
        agencies = agencies.filter(status=status)

    status_counts = {
        row["status"]: row["count"]
        for row in Agency.objects.values("status").annotate(count=Count("id"))
    }
    status_labels = {
        "pending": "Pending",
        "approved": "Approved",
        "rejected": "Rejected",
        "suspended": "Suspended",
    }
    status_filters = [("all", "All", Agency.objects.count())]
    status_filters.extend(
        (value, status_labels[value], status_counts.get(value, 0))
        for value, _label in Agency.STATUS_CHOICES
    )

    return render(
        request,
        "agencies/list.html",
        {
            "agencies": agencies,
            "selected_status": status,
            "status_filters": status_filters,
        },
    )


@superadmin_required
def agency_create(request):
    form = AgencyForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        agency = form.save()
        messages.success(request, "Agency created and marked Pending.")
        return redirect("agencies:detail", pk=agency.pk)

    return render(
        request,
        "agencies/form.html",
        {"form": form, "is_edit": False},
    )


@superadmin_required
def agency_detail(request, pk):
    agency = get_object_or_404(Agency, pk=pk)
    return render(
        request,
        "agencies/detail.html",
        {"agency": agency, "categories": agency.categories.all()},
    )


@superadmin_required
def agency_edit(request, pk):
    agency = get_object_or_404(Agency, pk=pk)
    form = AgencyForm(request.POST or None, instance=agency)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Agency details updated.")
        return redirect("agencies:detail", pk=agency.pk)

    return render(
        request,
        "agencies/form.html",
        {"form": form, "agency": agency, "is_edit": True},
    )


@superadmin_required
@require_POST
def agency_approve(request, pk):
    agency = get_object_or_404(Agency, pk=pk)
    approve_agency(agency, request.user)
    messages.success(request, "Agency approved.")
    return redirect("agencies:detail", pk=agency.pk)


@superadmin_required
@require_POST
def agency_reject(request, pk):
    agency = get_object_or_404(Agency, pk=pk)
    reason = request.POST.get("reason", "").strip()
    if not reason:
        messages.error(request, "A rejection reason is required.")
        return redirect("agencies:detail", pk=agency.pk)

    reject_agency(agency, request.user, reason)
    messages.success(request, "Agency rejected.")
    return redirect("agencies:detail", pk=agency.pk)


@superadmin_required
@require_POST
def agency_suspend(request, pk):
    agency = get_object_or_404(Agency, pk=pk)
    suspend_agency(agency, request.user)
    messages.success(request, "Agency suspended.")
    return redirect("agencies:detail", pk=agency.pk)
