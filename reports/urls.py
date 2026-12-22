from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("report/", views.submit, name="submit"),
    path("report/done/<str:code>/", views.done, name="done"),
    path("track/", views.track, name="track"),
    path("track/<str:code>/", views.status, name="status"),
]
