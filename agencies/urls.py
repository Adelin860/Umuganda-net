from django.urls import path

from . import views

app_name = "agencies"

urlpatterns = [
    path("", views.agency_list, name="list"),
    path("new/", views.agency_create, name="create"),
    path("<int:pk>/", views.agency_detail, name="detail"),
    path("<int:pk>/edit/", views.agency_edit, name="edit"),
    path("<int:pk>/approve/", views.agency_approve, name="approve"),
    path("<int:pk>/reject/", views.agency_reject, name="reject"),
    path("<int:pk>/suspend/", views.agency_suspend, name="suspend"),
]
