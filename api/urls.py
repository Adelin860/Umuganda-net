from django.urls import path

from . import views

app_name = "api"

urlpatterns = [
    path("auth/login/", views.auth_login, name="auth_login"),
    path("auth/logout/", views.auth_logout, name="auth_logout"),
    path("me/", views.me, name="me"),
    path("public/stats/", views.public_stats, name="public_stats"),
    path(
        "public/categories/",
        views.public_categories,
        name="public_categories",
    ),
    path(
        "public/agencies/",
        views.public_agencies,
        name="public_agencies",
    ),
    path(
        "public/reports/",
        views.public_report_create,
        name="public_report_create",
    ),
    path(
        "public/reports/<str:code>/",
        views.public_report_lookup,
        name="public_report_lookup",
    ),
    path(
        "public/schedules/",
        views.public_schedule_list,
        name="public_schedule_list",
    ),
    path("agency/summary/", views.agency_summary_view, name="agency_summary"),
    path(
        "agency/reports/",
        views.agency_report_list,
        name="agency_report_list",
    ),
    path(
        "agency/reports/<int:pk>/",
        views.agency_report_detail,
        name="agency_report_detail",
    ),
    path(
        "agency/reports/<int:pk>/status/",
        views.agency_report_status,
        name="agency_report_status",
    ),
    path(
        "agency/reports/map/",
        views.agency_report_map,
        name="agency_report_map",
    ),
    path(
        "agency/schedules/",
        views.agency_schedule_list,
        name="agency_schedule_list",
    ),
    path(
        "agency/schedules/<int:pk>/",
        views.agency_schedule_detail,
        name="agency_schedule_detail",
    ),
    path("admin/summary/", views.admin_summary_view, name="admin_summary"),
    path(
        "admin/reports/",
        views.admin_report_list,
        name="admin_report_list",
    ),
    path(
        "admin/reports/<int:pk>/",
        views.admin_report_detail,
        name="admin_report_detail",
    ),
    path(
        "admin/reports/<int:pk>/status/",
        views.admin_report_status,
        name="admin_report_status",
    ),
    path(
        "admin/reports/<int:pk>/assign/",
        views.admin_report_assign,
        name="admin_report_assign",
    ),
    path(
        "admin/agencies/<int:agency_pk>/route-waiting/",
        views.admin_route_waiting,
        name="admin_route_waiting",
    ),
    path(
        "admin/reports/map/",
        views.admin_report_map,
        name="admin_report_map",
    ),
    path(
        "admin/agencies/",
        views.admin_agency_list,
        name="admin_agency_list",
    ),
    path(
        "admin/agencies/<int:pk>/",
        views.admin_agency_detail,
        name="admin_agency_detail",
    ),
    path(
        "admin/agencies/<int:pk>/approve/",
        views.admin_agency_approve,
        name="admin_agency_approve",
    ),
    path(
        "admin/agencies/<int:pk>/reject/",
        views.admin_agency_reject,
        name="admin_agency_reject",
    ),
    path(
        "admin/agencies/<int:pk>/suspend/",
        views.admin_agency_suspend,
        name="admin_agency_suspend",
    ),
    path(
        "admin/schedules/",
        views.admin_schedule_list,
        name="admin_schedule_list",
    ),
    path(
        "admin/schedules/<int:pk>/",
        views.admin_schedule_detail,
        name="admin_schedule_detail",
    ),
]
