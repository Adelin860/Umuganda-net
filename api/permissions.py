from rest_framework.permissions import BasePermission

from accounts.services import login_block_reason

from .errors import AccountBlocked


class IsSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_superuser
        )


class IsAgencyStaff(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or user.is_superuser:
            return False

        profile = getattr(user, "profile", None)
        if profile is None or profile.agency is None:
            return False

        reason = login_block_reason(user)
        if reason:
            raise AccountBlocked(reason)
        return True
