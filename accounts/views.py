from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from .services import login_block_reason


def redirect_after_login(request):
    next_url = request.GET.get("next")
    # url_has_allowed_host_and_scheme prevents an external redirect.
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)

    if request.user.is_superuser:
        return redirect("dashboard:home")

    # getattr avoids crashing for a user who has no Profile.
    profile = getattr(request.user, "profile", None)
    if profile is not None and profile.agency is not None:
        if login_block_reason(request.user) is None:
            return redirect("portal:home")

    return redirect("core:home")
