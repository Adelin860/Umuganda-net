from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from agencies.models import Agency
from agencies.services import approve_agency, suspend_agency
from collection.models import CollectionSchedule, ReportSchedule
from reports.models import Report
from reports.services import change_status, submit_report

from .services import portal_dashboard_data


class PortalAccessTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.superuser = self.User.objects.create_superuser(
            username="root",
            password="test-password",
        )
        self.agency = Agency.objects.create(name="WASAC", short_name="WASAC")
        self.staff = self.User.objects.create_user(
            username="wasac_ops",
            password="test-password",
        )
        Profile.objects.create(user=self.staff, agency=self.agency)

    def login(self, username):
        return self.client.post(
            reverse("accounts:login"),
            {"username": username, "password": "test-password"},
            follow=True,
        )

    def test_superuser_login_lands_on_control(self):
        response = self.login(self.superuser.username)
        self.assertEqual(response.request["PATH_INFO"], reverse("dashboard:home"))

    def test_approved_staff_login_lands_on_portal(self):
        approve_agency(self.agency, self.superuser)
        response = self.login(self.staff.username)
        self.assertEqual(response.request["PATH_INFO"], reverse("portal:home"))

    def test_suspended_agency_locks_existing_session(self):
        approve_agency(self.agency, self.superuser)
        self.login(self.staff.username)
        suspend_agency(self.agency, self.superuser)

        response = self.client.get(reverse("portal:home"), follow=True)
        self.assertEqual(response.request["PATH_INFO"], reverse("accounts:login"))
        self.assertContains(
            response,
            "Your agency has been suspended.",
        )

    def test_anonymous_portal_redirects_to_login(self):
        response = self.client.get(reverse("portal:home"))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('portal:home')}",
        )

    def test_staff_cannot_open_control(self):
        approve_agency(self.agency, self.superuser)
        self.client.force_login(self.staff)
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 403)

    def test_superuser_can_open_portal(self):
        self.client.force_login(self.superuser)
        response = self.client.get(reverse("portal:home"))
        self.assertEqual(response.status_code, 200)

    def test_user_without_profile_gets_403_at_portal(self):
        user = self.User.objects.create_user(
            username="no-profile",
            password="test-password",
        )
        self.client.force_login(user)
        response = self.client.get(reverse("portal:home"))
        self.assertEqual(response.status_code, 403)

    def test_safe_next_is_respected(self):
        self.client.force_login(self.superuser)
        response = self.client.get(
            f"{reverse('accounts:redirect')}?next={reverse('agencies:list')}"
        )
        self.assertRedirects(
            response,
            reverse("agencies:list"),
            fetch_redirect_response=False,
        )

    def test_queue_isolated_by_agency(self):
        approve_agency(self.agency, self.superuser)
        category = self.agency.categories.create(
            name="Water leak",
            kind="infrastructure",
        )
        own_report = submit_report(category=category, description="Own")

        other_agency = Agency.objects.create(name="REG", short_name="REG")
        approve_agency(other_agency, self.superuser)
        other_category = other_agency.categories.create(
            name="Road",
            kind="infrastructure",
        )
        foreign_report = submit_report(
            category=other_category,
            description="Foreign",
        )

        self.client.force_login(self.staff)
        response = self.client.get(reverse("portal:report_list"))
        self.assertContains(response, own_report.tracking_code)
        self.assertNotContains(response, foreign_report.tracking_code)

        response = self.client.get(
            reverse("portal:report_detail", kwargs={"pk": foreign_report.pk})
        )
        self.assertEqual(response.status_code, 404)

    def test_staff_can_update_own_report(self):
        approve_agency(self.agency, self.superuser)
        category = self.agency.categories.create(
            name="Water leak",
            kind="infrastructure",
        )
        report = submit_report(category=category, description="Own")
        self.client.force_login(self.staff)

        response = self.client.post(
            reverse("portal:report_status", kwargs={"pk": report.pk}),
            {"status": "verified", "note": "Checked"},
        )

        report.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(report.status, "verified")

    def test_staff_schedules_waste_report_with_schedule(self):
        approve_agency(self.agency, self.superuser)
        category = self.agency.categories.create(
            name="Waste bin",
            kind="waste",
        )
        report = submit_report(
            category=category,
            description="Waste",
            district="Gasabo",
        )
        schedule = CollectionSchedule.objects.create(
            agency=self.agency,
            district="Gasabo",
            weekday="tue",
            time_window="06:00-10:00",
        )
        self.client.force_login(self.staff)
        self.client.post(
            reverse("portal:report_status", kwargs={"pk": report.pk}),
            {"status": "verified", "note": ""},
        )

        response = self.client.post(
            reverse("portal:report_status", kwargs={"pk": report.pk}),
            {"status": "scheduled", "schedule": schedule.pk, "note": ""},
        )

        report.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(report.status, "scheduled")
        self.assertEqual(
            ReportSchedule.objects.get(report=report).schedule,
            schedule,
        )

    def test_portal_analytics_cards_and_map(self):
        approve_agency(self.agency, self.superuser)
        category = self.agency.categories.create(
            name="Water leak",
            kind="infrastructure",
        )
        open_report = submit_report(
            category=category,
            description="Open",
            latitude="-1.944100",
            longitude="30.061900",
        )
        resolved_report = submit_report(
            category=category,
            description="Resolved",
        )
        change_status(resolved_report, "verified", self.superuser)
        change_status(resolved_report, "dispatched", self.superuser)
        change_status(resolved_report, "resolved", self.superuser)

        other_agency = Agency.objects.create(name="REG", short_name="REG")
        approve_agency(other_agency, self.superuser)
        other_category = other_agency.categories.create(
            name="Road",
            kind="infrastructure",
        )
        submit_report(
            category=other_category,
            description="Foreign",
            latitude="-1.900000",
            longitude="30.100000",
        )

        self.client.force_login(self.staff)
        response = self.client.get(reverse("portal:home"))
        self.assertEqual(response.context["total_reports"], 2)
        self.assertEqual(response.context["open_count"], 1)
        self.assertEqual(response.context["resolved_count"], 1)
        self.assertEqual(response.context["unassigned_count"], 0)
        self.assertEqual(len(response.context["map_reports"]), 1)
        self.assertEqual(
            response.context["map_reports"][0]["code"],
            open_report.tracking_code,
        )

    def test_dashboard_chart_data_uses_real_report_dates(self):
        approve_agency(self.agency, self.superuser)
        category = self.agency.categories.create(
            name="Water leak",
            kind="infrastructure",
        )
        current = submit_report(category=category, description="Current")
        previous = submit_report(category=category, description="Previous")
        Report.objects.filter(pk=previous.pk).update(
            created_at=timezone.now() - timedelta(days=8)
        )

        self.client.force_login(self.staff)
        response = self.client.get(
            f"{reverse('portal:home')}?range=7d&period=week"
        )

        self.assertEqual(response.context["total_reports"], 1)
        self.assertEqual(response.context["total_delta"], 0)
        self.assertEqual(response.context["latest_volume"], 1)
        self.assertEqual(len(response.context["volume_bars"]), 7)
        self.assertEqual(len(response.context["trend_values"]), 7)
        self.assertEqual(
            response.context["recent_reports"][0].pk,
            current.pk,
        )

        response = self.client.get(
            f"{reverse('portal:home')}?range=30d&period=month"
        )
        self.assertEqual(len(response.context["volume_bars"]), 12)

    def test_dashboard_service_matches_template_context(self):
        approve_agency(self.agency, self.superuser)
        category = self.agency.categories.create(
            name="Water leak",
            kind="infrastructure",
        )
        submit_report(category=category, description="One")
        self.client.force_login(self.staff)

        response = self.client.get(reverse("portal:home"))
        service_data = portal_dashboard_data(self.agency)
        self.assertEqual(
            response.context["total_reports"],
            service_data["total_reports"],
        )
        self.assertEqual(
            response.context["open_count"],
            service_data["open_count"],
        )
        self.assertEqual(
            response.context["recent_reports"][0].pk,
            service_data["recent_reports"][0].pk,
        )
