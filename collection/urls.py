from django.urls import path

from . import views

app_name = "collection"

urlpatterns = [
    path("schedules/", views.public_schedules, name="public_schedules"),
    path(
        "agency/schedules/",
        views.schedule_list,
        name="schedule_list",
    ),
    path(
        "agency/schedules/new/",
        views.schedule_create,
        name="schedule_create",
    ),
    path(
        "agency/schedules/<int:pk>/edit/",
        views.schedule_edit,
        name="schedule_edit",
    ),
]
