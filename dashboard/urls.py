from django.urls import path
from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("reports/", views.report_list, name="report_list"),
    path("reports/<int:pk>/", views.report_detail, name="report_detail"),
    path(
        "reports/<int:pk>/status/",
        views.report_status,
        name="report_status",
    ),
    path(
        "reports/<int:pk>/assign/",
        views.report_assign,
        name="report_assign",
    ),
    path(
        "reports/route-waiting/<int:agency_pk>/",
        views.route_waiting,
        name="route_waiting",
    ),
]