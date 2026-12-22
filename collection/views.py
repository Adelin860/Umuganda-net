from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import agency_staff_required

from .forms import ScheduleForm
from .models import CollectionSchedule


def _staff_agency(request):
    # getattr avoids crashing for a superuser with no Profile.
    profile = getattr(request.user, "profile", None)
    return profile.agency if profile else None


@agency_staff_required
def schedule_list(request):
    agency = _staff_agency(request)
    schedules = CollectionSchedule.objects.select_related("agency")
    if not request.user.is_superuser:
        schedules = schedules.filter(agency=agency)

    district = request.GET.get("district")
    if district:
        schedules = schedules.filter(district__icontains=district)

    return render(
        request,
        "collection/schedule_list.html",
        {
            "schedules": schedules,
            "district": district,
            "is_superuser": request.user.is_superuser,
        },
    )


@agency_staff_required
def schedule_create(request):
    agency = _staff_agency(request)
    if not request.user.is_superuser and agency is None:
        return redirect("accounts:login")

    form = ScheduleForm(
        request.POST or None,
        is_superuser=request.user.is_superuser,
    )
    if request.method == "POST" and form.is_valid():
        schedule = form.save(commit=False)
        if not request.user.is_superuser:
            schedule.agency = agency
        schedule.save()
        messages.success(request, "Collection schedule created.")
        return redirect("collection:schedule_list")

    return render(
        request,
        "collection/schedule_form.html",
        {"form": form, "is_edit": False},
    )


@agency_staff_required
def schedule_edit(request, pk):
    agency = _staff_agency(request)
    schedules = CollectionSchedule.objects.all()
    if not request.user.is_superuser:
        schedules = schedules.filter(agency=agency)
    schedule = get_object_or_404(schedules, pk=pk)

    form = ScheduleForm(
        request.POST or None,
        instance=schedule,
        is_superuser=request.user.is_superuser,
    )
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        if not request.user.is_superuser:
            updated.agency = agency
        updated.save()
        messages.success(request, "Collection schedule updated.")
        return redirect("collection:schedule_list")

    return render(
        request,
        "collection/schedule_form.html",
        {"form": form, "schedule": schedule, "is_edit": True},
    )


def public_schedules(request):
    schedules = CollectionSchedule.objects.select_related("agency")
    district = request.GET.get("district")
    weekday = request.GET.get("day")
    status = request.GET.get("status", "active")
    if district:
        schedules = schedules.filter(district__icontains=district)
    if weekday:
        schedules = schedules.filter(weekday=weekday)
    if status == "active":
        schedules = schedules.filter(active=True)
    elif status == "inactive":
        schedules = schedules.filter(active=False)

    return render(
        request,
        "collection/public_schedules.html",
        {
            "schedules": schedules,
            "district": district,
            "selected_day": weekday,
            "selected_status": status,
            "districts": ["Gasabo", "Kicukiro", "Nyarugenge"],
            "weekday_choices": CollectionSchedule.WEEKDAY_CHOICES,
        },
    )

# Create your views here.
