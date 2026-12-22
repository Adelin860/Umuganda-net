from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from agencies.models import Agency, Category
from agencies.services import approve_agency
from reports.services import submit_report


class CorePageTests(TestCase):
    def test_landing_page_loads(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Report issue")

    def test_custom_404_page_is_used(self):
        response = self.client.get("/this-page-does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)

    def test_landing_uses_real_latest_report_preview(self):
        superuser = get_user_model().objects.create_superuser(
            username="root",
            password="test-password",
        )
        agency = Agency.objects.create(name="WASAC", short_name="WASAC")
        approve_agency(agency, superuser)
        category = Category.objects.create(
            name="Water leak",
            kind="infrastructure",
            agency=agency,
        )
        report = submit_report(
            category=category,
            description="Real report",
            district="Gasabo",
        )

        response = self.client.get(reverse("core:home"))
        self.assertContains(response, report.tracking_code)
        self.assertContains(response, "Latest report")
        self.assertNotContains(response, "Example report preview")
