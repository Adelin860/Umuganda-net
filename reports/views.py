import time

from django.shortcuts import redirect, render

from .forms import ReportForm, TrackingCodeForm
from .models import Report
from .services import submit_report


def submit(request):
    if request.method == "POST":
        form = ReportForm(request.POST, request.FILES)
        if request.POST.get("website"):
            return redirect("reports:done", code="UMG-HONEYPOT")
    else:
        category_id = request.GET.get("category")
        initial = {"category": category_id} if category_id else None
        form = ReportForm(initial=initial)

    if request.method == "POST" and form.is_valid():
        # request.session stores the cooldown timestamp for this browser.
        last_submission = request.session.get("report_last_submission")
        if last_submission and time.time() - last_submission < 30:
            form.add_error(None, "Please wait 30 seconds before submitting again.")
        else:
            data = form.cleaned_data.copy()
            data.pop("website", None)
            report = submit_report(**data)
            request.session["report_last_submission"] = time.time()
            return redirect("reports:done", code=report.tracking_code)

    return render(request, "reports/submit.html", {"form": form})


def done(request, code):
    return render(request, "reports/done.html", {"code": code})


def track(request):
    if request.method == "POST":
        form = TrackingCodeForm(request.POST)
        if form.is_valid():
            return redirect(
                "reports:status",
                code=form.cleaned_data["code"],
            )
    else:
        form = TrackingCodeForm()

    return render(request, "reports/track.html", {"form": form})


def status(request, code):
    report = Report.objects.filter(tracking_code__iexact=code).first()
    if report is None:
        return render(
            request,
            "reports/not_found.html",
            {"code": code},
            status=404,
        )

    # getattr avoids an exception when no collection schedule is linked.
    report_schedule = getattr(report, "report_schedule", None)
    schedule = report_schedule.schedule if report_schedule else None

    if report.category.kind == "infrastructure":
        workflow = ["submitted", "verified", "dispatched", "resolved"]
    else:
        workflow = ["submitted", "verified", "scheduled", "collected"]
    current_step_index = (
        workflow.index(report.status)
        if report.status in workflow
        else -1
    )

    return render(
        request,
        "reports/status.html",
        {
            "report": report,
            "history": report.history.all(),
            "workflow": workflow,
            "current_index": current_step_index,
            "schedule": schedule,
        },
    )
