from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from .services import login_block_reason


class PlatformLoginForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        # AuthenticationForm performs the normal active-user checks first.
        super().confirm_login_allowed(user)
        reason = login_block_reason(user)
        if reason:
            raise ValidationError(reason, code="blocked")