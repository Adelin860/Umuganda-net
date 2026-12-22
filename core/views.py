from django.shortcuts import render
from agencies.models import Agency, Category
from reports.models import Report


def home(request):
    agencies = Agency.objects.filter(status="approved")
    # select_related loads each category's agency in the same query.
    categories = Category.objects.filter(agency__status="approved").select_related("agency")
    latest_report = Report.objects.select_related("category", "agency").order_by(
        "-created_at"
    ).first()

    context = {
        "agencies": agencies,
        "infrastructure": categories.filter(kind="infrastructure"),
        "waste": categories.filter(kind="waste"),
        "agency_count": agencies.count(),
        "category_count": categories.count(),
        "report_count": Report.objects.count(),
        "resolved_count": Report.objects.filter(
            status__in=["resolved", "collected"]
        ).count(),
        "latest_report": latest_report,
    }
    return render(request, "home.html", context)