from django.shortcuts import render
from agencies.models import Agency, Category


def home(request):
    agencies = Agency.objects.filter(status="approved")
    categories = Category.objects.filter(agency__status="approved").select_related("agency")

    context = {
        "agencies": agencies,
        "infrastructure": categories.filter(kind="infrastructure"),
        "waste": categories.filter(kind="waste"),
        "agency_count": agencies.count(),
        "category_count": categories.count(),
    }
    return render(request, "core/home.html", context)