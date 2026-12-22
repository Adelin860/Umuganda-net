from django.contrib.auth import views as auth_views
from django.urls import path

from .forms import PlatformLoginForm
from .views import redirect_after_login

app_name = "accounts"

urlpatterns = [
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="accounts/login.html",
            redirect_authenticated_user=True,
            authentication_form=PlatformLoginForm,
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("redirect/", redirect_after_login, name="redirect"),
]