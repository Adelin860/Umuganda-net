from django.contrib.auth import get_user_model

from .models import Profile


def login_block_reason(user):
    if user.is_superuser:
        return None

    # getattr returns None for users who do not have a Profile.
    profile = getattr(user, "profile", None)
    if profile is None or profile.agency is None:
        return "Your account is not linked to an agency. Please contact the administrator."

    status = profile.agency.status
    if status == "pending":
        return "Your agency is still awaiting approval by the administrator."
    if status == "rejected":
        return "Your agency's application was rejected. Please contact the administrator."
    if status == "suspended":
        return "Your agency has been suspended. Please contact the administrator."
    if status == "approved":
        return None
    return "Your agency is not available. Please contact the administrator."


def create_agency_staff(
    agency,
    username,
    password,
    email="",
    first_name="",
    last_name="",
):
    user = get_user_model().objects.create_user(
        username=username,
        password=password,
        email=email,
        first_name=first_name,
        last_name=last_name,
        is_staff=False,
    )
    Profile.objects.create(user=user, agency=agency)
    return user
