from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from agencies.models import Agency
from agencies.services import approve_agency, reject_agency, suspend_agency

from .forms import PlatformLoginForm
from .models import Profile
from .services import login_block_reason


class LoginRuleTests(TestCase):
    def setUp(self):
        self.superuser = get_user_model().objects.create_superuser(
            username="root",
            password="test-password",
        )
        self.agency = Agency.objects.create(name="WASAC", short_name="WASAC")

    def create_user(self, username):
        return get_user_model().objects.create_user(
            username=username,
            password="test-password",
        )

    def test_superuser_without_profile_allowed(self):
        self.assertIsNone(login_block_reason(self.superuser))

    def test_user_without_profile_blocked(self):
        user = self.create_user("no-profile")
        self.assertEqual(
            login_block_reason(user),
            "Your account is not linked to an agency. Please contact the administrator.",
        )

    def test_profile_without_agency_blocked(self):
        user = self.create_user("no-agency")
        Profile.objects.create(user=user)
        self.assertEqual(
            login_block_reason(user),
            "Your account is not linked to an agency. Please contact the administrator.",
        )

    def test_pending_rejected_and_suspended_agencies_blocked(self):
        user = self.create_user("blocked")
        profile = Profile.objects.create(user=user, agency=self.agency)

        self.assertEqual(
            login_block_reason(user),
            "Your agency is still awaiting approval by the administrator.",
        )

        reject_agency(self.agency, self.superuser, "Not eligible")
        profile.agency.refresh_from_db()
        self.assertEqual(
            login_block_reason(user),
            "Your agency's application was rejected. Please contact the administrator.",
        )

        suspend_agency(self.agency, self.superuser)
        profile.agency.refresh_from_db()
        self.assertEqual(
            login_block_reason(user),
            "Your agency has been suspended. Please contact the administrator.",
        )

    def test_approved_agency_allowed(self):
        user = self.create_user("approved")
        Profile.objects.create(user=user, agency=self.agency)
        approve_agency(self.agency, self.superuser)
        self.assertIsNone(login_block_reason(user))

    def test_blocked_login_post_returns_reason(self):
        user = self.create_user("blocked-login")
        Profile.objects.create(user=user, agency=self.agency)

        response = self.client.post(
            reverse("accounts:login"),
            {"username": user.username, "password": "test-password"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Your agency is still awaiting approval by the administrator.",
        )
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_approved_agency_login_post_succeeds(self):
        user = self.create_user("approved-login")
        Profile.objects.create(user=user, agency=self.agency)
        approve_agency(self.agency, self.superuser)

        response = self.client.post(
            reverse("accounts:login"),
            {"username": user.username, "password": "test-password"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            int(self.client.session["_auth_user_id"]),
            user.pk,
        )
        self.assertEqual(self.client.get(reverse("dashboard:home")).status_code, 403)

    def test_non_superuser_dashboard_uses_custom_403_page(self):
        user = self.create_user("forbidden")
        self.client.force_login(user)
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Access denied", status_code=403)

    def test_superuser_login_reaches_control_dashboard(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": self.superuser.username, "password": "test-password"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get(reverse("dashboard:home")).status_code, 200)

    def test_suspending_agency_blocks_same_user_again(self):
        user = self.create_user("suspend-login")
        Profile.objects.create(user=user, agency=self.agency)
        approve_agency(self.agency, self.superuser)
        self.assertIsNone(login_block_reason(user))

        suspend_agency(self.agency, self.superuser)
        self.assertEqual(
            login_block_reason(user),
            "Your agency has been suspended. Please contact the administrator.",
        )

    def test_email_instead_of_username_has_normal_error(self):
        user = self.create_user("email-login")
        user.email = "staff@example.com"
        user.save()
        Profile.objects.create(user=user, agency=self.agency)
        approve_agency(self.agency, self.superuser)

        form = PlatformLoginForm(
            data={
                "username": "staff@example.com",
                "password": "test-password",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("__all__", form.errors)
