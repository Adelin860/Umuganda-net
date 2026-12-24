from django.core.cache import cache
from io import BytesIO
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import Profile
from agencies.models import Agency, Category
from agencies.services import approve_agency, suspend_agency
from collection.models import CollectionSchedule
from reports.models import Report
from reports.services import change_status, submit_report


class ApiTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.User = get_user_model()
        self.superuser = self.User.objects.create_superuser(
            username="root",
            password="test-password",
        )
        self.agency = Agency.objects.create(
            name="WASAC",
            short_name="WASAC",
        )
        approve_agency(self.agency, self.superuser)
        self.category = Category.objects.create(
            name="Water leak",
            kind="infrastructure",
            agency=self.agency,
        )
        self.staff = self.User.objects.create_user(
            username="staff",
            password="test-password",
        )
        Profile.objects.create(user=self.staff, agency=self.agency)
        self.staff_token = Token.objects.create(user=self.staff)
        self.admin_token = Token.objects.create(user=self.superuser)

    def auth(self, token):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def report(self, **kwargs):
        data = {
            "category": self.category,
            "description": "A leak near the road",
            "district": "Gasabo",
            "latitude": "-1.950000",
            "longitude": "30.050000",
        }
        data.update(kwargs)
        return submit_report(**data)

    def test_login_success_failure_and_logout(self):
        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "staff", "password": "test-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.data)
        self.assertEqual(response.data["user"]["role"], "agency_staff")

        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "staff@example.com", "password": "test-password"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "invalid_credentials")

        token = response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "staff", "password": "test-password"},
        ).data["token"]
        self.auth(Token.objects.get(key=token))
        response = self.client.post("/api/v1/auth/logout/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Token.objects.filter(key=token).exists())

    def test_pending_rejected_and_suspended_login_blocked(self):
        pending = Agency.objects.create(name="Pending", short_name="PEND")
        pending_staff = self.User.objects.create_user(
            username="pending",
            password="test-password",
        )
        Profile.objects.create(user=pending_staff, agency=pending)

        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "pending", "password": "test-password"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "account_blocked")

        pending.status = "rejected"
        pending.save(update_fields=["status"])
        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "pending", "password": "test-password"},
        )
        self.assertEqual(response.status_code, 403)

        suspend_agency(pending, self.superuser)
        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "pending", "password": "test-password"},
        )
        self.assertEqual(response.status_code, 403)

    def test_me_and_suspended_token_stops_immediately(self):
        self.auth(self.staff_token)
        response = self.client.get("/api/v1/me/")
        self.assertEqual(response.status_code, 200)

        suspend_agency(self.agency, self.superuser)
        response = self.client.get("/api/v1/agency/summary/")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "account_blocked")

    def test_public_stats_categories_and_agencies(self):
        self.report()
        response = self.client.get("/api/v1/public/stats/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["reports_total"], 1)

        response = self.client.get("/api/v1/public/categories/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["agency"]["short_name"], "WASAC")

        response = self.client.get("/api/v1/public/agencies/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["short_name"], "WASAC")

    def test_public_report_lookup_private_fields_absent(self):
        report = self.report(
            reporter_name="Private",
            reporter_phone="0780000000",
        )
        response = self.client.get(
            f"/api/v1/public/reports/{report.tracking_code.lower()}/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("reporter_name", response.data)
        self.assertNotIn("reporter_phone", response.data)
        self.assertNotIn("changed_by", str(response.data))

    def test_agency_report_search_and_ordering(self):
        first = self.report(description="Alpha")
        second = self.report(description="Beta", location_text="Search marker")
        self.auth(self.staff_token)

        response = self.client.get(
            "/api/v1/agency/reports/?search=Search%20marker"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.data["results"]],
            [second.pk],
        )

        response = self.client.get(
            "/api/v1/agency/reports/?ordering=created_at"
        )
        self.assertEqual(
            [row["id"] for row in response.data["results"]],
            [first.pk, second.pk],
        )
        self.assertLessEqual(
            len(response.data["results"][0]["description_excerpt"]),
            140,
        )

    def test_agency_isolation_and_permission_matrix(self):
        report = self.report()
        other_agency = Agency.objects.create(name="REG", short_name="REG")
        approve_agency(other_agency, self.superuser)
        other_category = Category.objects.create(
            name="Road",
            kind="infrastructure",
            agency=other_agency,
        )
        foreign = submit_report(
            category=other_category,
            description="Foreign",
        )

        response = self.client.get("/api/v1/agency/reports/")
        self.assertEqual(response.status_code, 401)

        self.auth(self.staff_token)
        response = self.client.get(
            f"/api/v1/agency/reports/{foreign.pk}/"
        )
        self.assertEqual(response.status_code, 404)
        response = self.client.get(
            f"/api/v1/agency/reports/{report.pk}/"
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.get(
            "/api/v1/agency/reports/?search=Foreign"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

        foreign_schedule = CollectionSchedule.objects.create(
            agency=other_agency,
            district="Gasabo",
            weekday="tue",
            time_window="06:00-10:00",
        )
        response = self.client.get(
            f"/api/v1/agency/schedules/{foreign_schedule.pk}/"
        )
        self.assertEqual(response.status_code, 404)

        self.auth(self.admin_token)
        response = self.client.get("/api/v1/agency/reports/")
        self.assertEqual(response.status_code, 403)

    def test_agency_status_transition_and_schedule_requirement(self):
        waste_category = Category.objects.create(
            name="Waste bin",
            kind="waste",
            agency=self.agency,
        )
        report = submit_report(
            category=waste_category,
            description="Waste",
            district="Gasabo",
        )
        self.auth(self.staff_token)

        response = self.client.post(
            f"/api/v1/agency/reports/{report.pk}/status/",
            {"status": "verified"},
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            f"/api/v1/agency/reports/{report.pk}/status/",
            {"status": "scheduled"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "validation_error")

        schedule = CollectionSchedule.objects.create(
            agency=self.agency,
            district="Gasabo",
            weekday="tue",
            time_window="06:00-10:00",
        )
        response = self.client.post(
            f"/api/v1/agency/reports/{report.pk}/status/",
            {"status": "scheduled", "schedule_id": schedule.pk},
        )
        self.assertEqual(response.status_code, 200)
        report.refresh_from_db()
        self.assertEqual(report.status, "scheduled")

        invalid = self.report()
        response = self.client.post(
            f"/api/v1/agency/reports/{invalid.pk}/status/",
            {"status": "resolved"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "invalid_transition")

    def test_admin_assign_reject_and_agency_status_write_rules(self):
        report = self.report()
        self.auth(self.admin_token)

        response = self.client.post(
            f"/api/v1/admin/reports/{report.pk}/assign/",
            {"agency_id": self.agency.pk},
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            f"/api/v1/admin/agencies/{self.agency.pk}/reject/",
            {"reason": ""},
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.post(
            "/api/v1/admin/agencies/",
            {
                "name": "New agency",
                "short_name": "NEW",
                "status": "approved",
            },
        )
        self.assertEqual(response.status_code, 201)
        agency = Agency.objects.get(short_name="NEW")
        self.assertEqual(agency.status, "pending")

        response = self.client.patch(
            f"/api/v1/admin/agencies/{agency.pk}/",
            {"status": "approved"},
        )
        self.assertEqual(response.status_code, 200)
        agency.refresh_from_db()
        self.assertEqual(agency.status, "pending")

    def test_admin_status_route_waiting_and_agency_lifecycle(self):
        report = self.report()
        report.agency = None
        report.save(update_fields=["agency"])
        self.auth(self.admin_token)

        response = self.client.post(
            f"/api/v1/admin/reports/{report.pk}/status/",
            {"status": "verified"},
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            f"/api/v1/admin/agencies/{self.agency.pk}/route-waiting/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["assigned"], 1)

        response = self.client.get(
            f"/api/v1/admin/agencies/{self.agency.pk}/"
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            f"/api/v1/admin/agencies/{self.agency.pk}/suspend/"
        )
        self.assertEqual(response.status_code, 200)
        self.agency.refresh_from_db()
        self.assertEqual(self.agency.status, "suspended")

        response = self.client.post(
            f"/api/v1/admin/agencies/{self.agency.pk}/approve/"
        )
        self.assertEqual(response.status_code, 200)
        self.agency.refresh_from_db()
        self.assertEqual(self.agency.status, "approved")

        schedule = CollectionSchedule.objects.create(
            agency=self.agency,
            district="Gasabo",
            weekday="tue",
            time_window="06:00-10:00",
        )
        response = self.client.patch(
            f"/api/v1/admin/schedules/{schedule.pk}/",
            {"active": False},
        )
        self.assertEqual(response.status_code, 200)
        schedule.refresh_from_db()
        self.assertFalse(schedule.active)

    def test_map_open_only_bbox_and_location_count(self):
        open_report = self.report(
            latitude="-1.950000",
            longitude="30.050000",
        )
        closed = self.report(
            latitude="-1.960000",
            longitude="30.060000",
        )
        change_status(closed, "verified", self.superuser)
        change_status(closed, "dispatched", self.superuser)
        change_status(closed, "resolved", self.superuser)
        missing = self.report(
            latitude=None,
            longitude=None,
        )

        self.auth(self.staff_token)
        response = self.client.get(
            "/api/v1/agency/reports/map/?bbox=30.0,-2.0,30.1,-1.9"
        )
        self.assertEqual(response.status_code, 200)
        codes = [
            feature["properties"]["tracking_code"]
            for feature in response.data["features"]
        ]
        self.assertIn(open_report.tracking_code, codes)
        self.assertNotIn(closed.tracking_code, codes)
        self.assertEqual(response.data["without_location"], 1)
        self.assertEqual(
            response.data["features"][0]["geometry"]["coordinates"],
            [30.05, -1.95],
        )

    def test_error_shape_and_not_found(self):
        response = self.client.get("/api/v1/public/reports/UMG-UNKNOWN/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["code"], "not_found")
        self.assertEqual(response.data["errors"], {})

        response = self.client.get("/api/v1/me/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["code"], "not_authenticated")

    def test_public_report_coordinates_and_honeypot(self):
        response = self.client.post(
            "/api/v1/public/reports/",
            {
                "category": self.category.pk,
                "description": "Missing coordinates",
                "website": "",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "validation_error")

        response = self.client.post(
            "/api/v1/public/reports/",
            {
                "category": self.category.pk,
                "description": "Honeypot",
                "latitude": "-1.95",
                "longitude": "30.05",
                "website": "spam",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Report.objects.count(), 0)

        pending_agency = Agency.objects.create(
            name="Pending",
            short_name="PEND",
        )
        pending_category = Category.objects.create(
            name="Pending issue",
            kind="infrastructure",
            agency=pending_agency,
        )
        cache.clear()
        response = self.client.post(
            "/api/v1/public/reports/",
            {
                "category": pending_category.pk,
                "description": "Pending agency",
                "latitude": "-1.95",
                "longitude": "30.05",
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_public_report_photo_and_throttle(self):
        image_bytes = BytesIO()
        Image.new("RGB", (1, 1)).save(image_bytes, format="PNG")
        photo = SimpleUploadedFile(
            "one.png",
            image_bytes.getvalue(),
            content_type="image/png",
        )
        response = self.client.post(
            "/api/v1/public/reports/",
            {
                "category": self.category.pk,
                "description": "Photo",
                "latitude": "-1.95",
                "longitude": "30.05",
                "photo": photo,
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 201)
        report = Report.objects.get(tracking_code=response.data["tracking_code"])
        self.assertTrue(report.photo.name.endswith(".jpg"))

        cache.clear()
        for _index in range(2):
            response = self.client.post(
                "/api/v1/public/reports/",
                {
                    "category": self.category.pk,
                    "description": "Throttle",
                    "latitude": "-1.95",
                    "longitude": "30.05",
                },
            )
            self.assertEqual(response.status_code, 201)
        response = self.client.post(
            "/api/v1/public/reports/",
            {
                "category": self.category.pk,
                "description": "Throttle",
                "latitude": "-1.95",
                "longitude": "30.05",
            },
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data["code"], "throttled")

    def test_agency_and_admin_summaries_and_schedules(self):
        self.report()
        self.auth(self.staff_token)
        response = self.client.get("/api/v1/agency/summary/?range=30d")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["totals"]["total"], 1)

        response = self.client.post(
            "/api/v1/agency/schedules/",
            {
                "district": "Gasabo",
                "weekday": "tue",
                "time_window": "06:00-10:00",
                "active": True,
            },
        )
        self.assertEqual(response.status_code, 201)
        schedule_id = response.data["id"]

        response = self.client.patch(
            f"/api/v1/agency/schedules/{schedule_id}/",
            {"active": False},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["active"])

        self.auth(self.admin_token)
        response = self.client.get("/api/v1/admin/summary/?range=30d")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["totals"]["total"], 1)

        response = self.client.post(
            "/api/v1/admin/schedules/",
            {
                "agency_id": self.agency.pk,
                "district": "Kicukiro",
                "weekday": "wed",
                "time_window": "08:00-12:00",
            },
        )
        self.assertEqual(response.status_code, 201)

        response = self.client.get("/api/v1/admin/agencies/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            any(row["short_name"] == "WASAC" for row in response.data)
        )

    def test_admin_report_search_ordering_and_map(self):
        first = self.report(description="Alpha")
        second = self.report(description="Search marker")
        self.auth(self.admin_token)

        response = self.client.get(
            "/api/v1/admin/reports/?search=Search%20marker"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.data["results"]],
            [second.pk],
        )

        response = self.client.get(
            "/api/v1/admin/reports/?ordering=created_at"
        )
        ids = [row["id"] for row in response.data["results"]]
        self.assertEqual(ids, [first.pk, second.pk])

        response = self.client.get("/api/v1/admin/reports/map/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("truncated", response.data)

        response = self.client.get(
            "/api/v1/admin/reports/?search=Search%20marker"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.data["results"]],
            [second.pk],
        )

    def test_map_truncation_flag(self):
        Report.objects.bulk_create(
            [
                Report(
                    tracking_code=f"UMG-{index:08d}",
                    category=self.category,
                    agency=self.agency,
                    description="Bulk",
                    latitude="-1.95",
                    longitude="30.05",
                    status="submitted",
                )
                for index in range(2001)
            ]
        )
        self.auth(self.admin_token)
        response = self.client.get("/api/v1/admin/reports/map/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["features"]), 2000)
        self.assertTrue(response.data["truncated"])

    def test_public_schedule_list_and_unknown_code_error(self):
        schedule = CollectionSchedule.objects.create(
            agency=self.agency,
            district="Gasabo",
            weekday="tue",
            time_window="06:00-10:00",
        )
        response = self.client.get(
            "/api/v1/public/schedules/?district=Gasabo"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["id"], schedule.pk)
        self.assertEqual(response.data[0]["agency"]["short_name"], "WASAC")

        response = self.client.get(
            "/api/v1/public/reports/UMG-UNKNOWN/"
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["code"], "not_found")
