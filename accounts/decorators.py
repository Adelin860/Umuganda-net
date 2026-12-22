from functools import wraps

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from .services import login_block_reason


def superadmin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_superuser:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapper


def agency_staff_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())

        # Check every request so a newly suspended agency locks staff out.
        reason = login_block_reason(request.user)
        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)

        # getattr avoids crashing for an authenticated user with no Profile.
        profile = getattr(request.user, "profile", None)
        if profile is None:
            raise PermissionDenied

        if reason:
            logout(request)
            messages.error(request, reason)
            return redirect("accounts:login")

        return view_func(request, *args, **kwargs)

    return wrapper