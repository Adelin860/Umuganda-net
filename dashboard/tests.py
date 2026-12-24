from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile
from agencies.models import Agency
from agencies.services import approve_agency
from reports.models import Report
from reports.services import change_status, submit_report

from .services import dashboard_data


class DashboardReportTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.superuser = self.User.objects.create_superuser(
            username="root",
            password="test-password",
        )
        self.agency = Agency.objects.create(name="WASAC", short_name="WASAC")
        approve_agency(self.agency, self.superuser)
        self.category = self.agency.categories.create(
            name="Water leak",
            kind="infrastructure",
        )
        self.report = submit_report(
            category=self.category,
            description="Test",
        )
        self.client.force_login(self.superuser)

    def test_report_list_and_filters(self):
        response = self.client.get(
            f"{reverse('dashboard:report_list')}?status=submitted"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.report.tracking_code)

    def test_superuser_can_update_and_assign(self):
        response = self.client.post(
            reverse("dashboard:report_status", kwargs={"pk": self.report.pk}),
            {"status": "verified", "note": ""},
        )
        self.report.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.report.status, "verified")

        self.report.agency = None
        self.report.save(update_fields=["agency"])
        response = self.client.post(
            reverse("dashboard:report_assign", kwargs={"pk": self.report.pk}),
            {"agency": self.agency.pk},
        )
        self.report.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.report.agency, self.agency)

    def test_dashboard_counts_unassigned_and_statuses(self):
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.context["unassigned"], 0)
        self.assertEqual(response.context["report_status_counts"]["submitted"], 1)

    def test_route_waiting_reports_from_dashboard(self):
        self.report.agency = None
        self.report.save(update_fields=["agency"])
        response = self.client.post(
            reverse(
                "dashboard:route_waiting",
                kwargs={"agency_pk": self.agency.pk},
            )
        )
        self.report.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.report.agency, self.agency)

    def test_staff_cannot_open_dashboard_reports(self):
        staff = self.User.objects.create_user(
            username="staff",
            password="test-password",
        )
        Profile.objects.create(user=staff, agency=self.agency)
        self.client.force_login(staff)
        response = self.client.get(reverse("dashboard:report_list"))
        self.assertEqual(response.status_code, 403)

    def test_analytics_aggregation_numbers(self):
        self.report.district = "Gasabo"
        self.report.save(update_fields=["district"])
        change_status(self.report, "verified", self.superuser)
        change_status(self.report, "dispatched", self.superuser)
        change_status(self.report, "resolved", self.superuser)
        now = timezone.now()
        Report.objects.filter(pk=self.report.pk).update(
            created_at=now - timedelta(hours=4),
            resolved_at=now,
        )

        second = submit_report(
            category=self.category,
            description="Second",
            district="Kicukiro",
        )

        response = self.client.get(reverse("dashboard:home"))
        agency = next(
            row for row in response.context["agency_rows"]
            if row.short_name == "WASAC"
        )
        self.assertEqual(agency.total_reports, 2)
        self.assertEqual(agency.open_reports, 1)
        self.assertEqual(agency.resolved_reports, 1)
        self.assertEqual(agency.avg_response_hours, 4.0)

        districts = {
            row["district"]: row
            for row in response.context["district_rows"]
        }
        self.assertEqual(districts["Gasabo"]["resolved"], 1)
        self.assertEqual(districts["Kicukiro"]["submitted"], 1)

        self.assertEqual(response.context["total_reports"], 2)
        self.assertEqual(response.context["open_reports"], 1)
        self.assertEqual(response.context["resolved_reports"], 1)

    def test_dashboard_map_contains_only_open_reports_with_coordinates(self):
        self.report.latitude = "-1.944100"
        self.report.longitude = "30.061900"
        self.report.save(update_fields=["latitude", "longitude"])
        second = submit_report(
            category=self.category,
            description="Second",
            latitude="-1.950000",
            longitude="30.070000",
        )
        change_status(second, "verified", self.superuser)
        change_status(second, "dispatched", self.superuser)
        change_status(second, "resolved", self.superuser)

        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(len(response.context["map_reports"]), 1)
        self.assertEqual(
            response.context["map_reports"][0]["code"],
            self.report.tracking_code,
        )

    def test_dashboard_service_matches_template_context(self):
        response = self.client.get(reverse("dashboard:home"))
        service_data = dashboard_data()
        self.assertEqual(
            response.context["total_reports"],
            service_data["total_reports"],
        )
        self.assertEqual(
            response.context["open_reports"],
            service_data["open_reports"],
        )
        self.assertEqual(
            response.context["agency_rows"][0].short_name,
            service_data["agency_rows"][0].short_name,
        )
