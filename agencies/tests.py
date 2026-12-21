from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse

from .models import Agency


class AgencyManagementTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="test-password",
        )
        self.staff = User.objects.create_user(
            username="staff",
            password="test-password",
        )

    def test_access_control(self):
        list_url = reverse("agencies:list")
        response = self.client.get(list_url)
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={list_url}",
        )

        self.client.force_login(self.staff)
        response = self.client.get(list_url)
        self.assertEqual(response.status_code, 403)

        self.client.force_login(self.superuser)
        response = self.client.get(list_url)
        self.assertEqual(response.status_code, 200)

    def test_create_saves_as_pending(self):
        self.client.force_login(self.superuser)
        response = self.client.post(
            reverse("agencies:create"),
            {
                "name": "Rwanda Water Authority",
                "short_name": "WASAC",
                "email": "info@wasac.rw",
                "phone": "123",
            },
        )

        agency = Agency.objects.get(short_name="WASAC")
        self.assertEqual(agency.status, "pending")
        self.assertRedirects(
            response,
            reverse("agencies:detail", kwargs={"pk": agency.pk}),
        )
        response = self.client.get(
            f"{reverse('agencies:list')}?status=pending"
        )
        self.assertContains(response, "WASAC")

    def test_approve_and_reject_flows(self):
        self.client.force_login(self.superuser)
        agency = Agency.objects.create(name="REG", short_name="REG")

        self.client.post(reverse("agencies:approve", kwargs={"pk": agency.pk}))
        agency.refresh_from_db()
        self.assertEqual(agency.status, "approved")
        self.assertEqual(agency.approved_by, self.superuser)
        self.assertIsNotNone(agency.approved_at)

        self.client.post(
            reverse("agencies:reject", kwargs={"pk": agency.pk}),
            {"reason": "Needs verification"},
        )
        agency.refresh_from_db()
        self.assertEqual(agency.status, "rejected")
        self.assertEqual(agency.rejection_reason, "Needs verification")
        response = self.client.get(
            reverse("agencies:detail", kwargs={"pk": agency.pk})
        )
        self.assertContains(response, "Needs verification")

    def test_reject_without_reason_is_refused(self):
        self.client.force_login(self.superuser)
        agency = Agency.objects.create(name="RTDA", short_name="RTDA")

        response = self.client.post(
            reverse("agencies:reject", kwargs={"pk": agency.pk}),
            {"reason": ""},
            follow=True,
        )

        agency.refresh_from_db()
        self.assertEqual(agency.status, "pending")
        self.assertContains(response, "A rejection reason is required.")

    def test_suspend_and_reinstate(self):
        self.client.force_login(self.superuser)
        agency = Agency.objects.create(name="District", short_name="DIST")
        self.client.post(reverse("agencies:approve", kwargs={"pk": agency.pk}))

        self.client.post(reverse("agencies:suspend", kwargs={"pk": agency.pk}))
        agency.refresh_from_db()
        self.assertEqual(agency.status, "suspended")

        self.client.post(reverse("agencies:approve", kwargs={"pk": agency.pk}))
        agency.refresh_from_db()
        self.assertEqual(agency.status, "approved")

    def test_state_changes_reject_get(self):
        self.client.force_login(self.superuser)
        agency = Agency.objects.create(name="Test", short_name="TEST")
        for action in ("approve", "reject", "suspend"):
            with self.subTest(action=action):
                response = self.client.get(
                    reverse(f"agencies:{action}", kwargs={"pk": agency.pk})
                )
                self.assertEqual(response.status_code, 405)

    def test_landing_page_lists_only_approved_agencies(self):
        Agency.objects.create(name="Pending Agency", short_name="PEND")
        Agency.objects.create(
            name="Approved Agency",
            short_name="APPR",
            status="approved",
        )

        response = self.client.get(reverse("core:home"))
        self.assertContains(response, "APPR")
        self.assertNotContains(response, "PEND")
