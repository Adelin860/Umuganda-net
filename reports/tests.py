import io
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from accounts.models import Profile
from agencies.models import Agency, Category
from agencies.services import approve_agency, suspend_agency

from .models import Report, StatusHistory
from .forms import ReportForm
from .services import (
    ALLOWED_TRANSITIONS,
    assign_agency,
    change_status,
    route_waiting_reports,
    submit_report,
    process_photo,
    validate_coordinates,
)


class ReportServiceTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.superuser = self.User.objects.create_superuser(
            username="root",
            password="test-password",
        )
        self.agency = Agency.objects.create(name="WASAC", short_name="WASAC")
        self.infrastructure = Category.objects.create(
            name="Water leak",
            kind="infrastructure",
            agency=self.agency,
        )
        self.waste = Category.objects.create(
            name="Waste bin",
            kind="waste",
            agency=self.agency,
        )
        self.staff = self.User.objects.create_user(
            username="staff",
            password="test-password",
        )
        Profile.objects.create(user=self.staff, agency=self.agency)

    def make_report(self, category=None):
        return submit_report(
            category=category or self.infrastructure,
            description="Test report",
        )

    def test_routing_approved_and_pending_agencies(self):
        pending = self.make_report()
        self.assertIsNone(pending.agency)

        approve_agency(self.agency, self.superuser)
        approved = self.make_report()
        self.assertEqual(approved.agency, self.agency)

    def test_submit_writes_initial_history(self):
        report = self.make_report()
        history = StatusHistory.objects.get(report=report)
        self.assertEqual(history.from_status, "")
        self.assertEqual(history.to_status, "submitted")

    def test_valid_transitions_and_history(self):
        approve_agency(self.agency, self.superuser)
        report = self.make_report()

        change_status(report, "verified", self.staff)
        change_status(report, "dispatched", self.staff)
        change_status(report, "resolved", self.staff)

        report.refresh_from_db()
        self.assertEqual(report.status, "resolved")
        self.assertIsNotNone(report.resolved_at)
        self.assertEqual(report.history.count(), 4)

    def test_waste_uses_scheduled_and_collected(self):
        approve_agency(self.agency, self.superuser)
        report = self.make_report(self.waste)
        change_status(report, "verified", self.staff)
        schedule = SimpleNamespace(
            agency_id=self.agency.pk,
            district=report.district,
        )
        change_status(report, "scheduled", self.staff, schedule=schedule)
        change_status(report, "collected", self.staff)
        self.assertEqual(report.status, "collected")

    def test_invalid_transitions_rejected(self):
        report = self.make_report()
        with self.assertRaises(ValidationError):
            change_status(report, "resolved", self.superuser)

    def test_every_invalid_transition_rejected(self):
        statuses = [
            "submitted",
            "verified",
            "dispatched",
            "scheduled",
            "resolved",
            "collected",
        ]
        report = self.make_report()

        for status in statuses:
            if status != "verified":
                with self.assertRaises(ValidationError):
                    change_status(report, status, self.superuser)

        change_status(report, "verified", self.superuser)
        for status in statuses:
            if status not in {"dispatched", "scheduled"}:
                with self.assertRaises(ValidationError):
                    change_status(report, status, self.superuser)

        change_status(report, "dispatched", self.superuser)
        for status in statuses:
            if status != "resolved":
                with self.assertRaises(ValidationError):
                    change_status(report, status, self.superuser)

        change_status(report, "resolved", self.superuser)
        for status in statuses:
            with self.assertRaises(ValidationError):
                change_status(report, status, self.superuser)

        approve_agency(self.agency, self.superuser)
        waste_report = self.make_report(self.waste)
        change_status(waste_report, "verified", self.superuser)
        schedule = SimpleNamespace(
            agency_id=self.agency.pk,
            district=waste_report.district,
        )
        change_status(
            waste_report,
            "scheduled",
            self.superuser,
            schedule=schedule,
        )
        for status in statuses:
            if status != "collected":
                with self.assertRaises(ValidationError):
                    change_status(waste_report, status, self.superuser)

    def test_wrong_kind_transition_rejected(self):
        approve_agency(self.agency, self.superuser)
        report = self.make_report(self.waste)
        change_status(report, "verified", self.staff)
        with self.assertRaises(ValidationError):
            change_status(report, "dispatched", self.staff)

    def test_scheduled_transition_requires_matching_schedule(self):
        approve_agency(self.agency, self.superuser)
        report = self.make_report(self.waste)
        change_status(report, "verified", self.superuser)

        with self.assertRaises(ValidationError):
            change_status(report, "scheduled", self.superuser)

        wrong_schedule = SimpleNamespace(
            agency_id=self.agency.pk,
            district="Kicukiro",
        )
        with self.assertRaises(ValidationError):
            change_status(
                report,
                "scheduled",
                self.superuser,
                schedule=wrong_schedule,
            )

    def test_staff_cannot_change_another_agency_report(self):
        other_agency = Agency.objects.create(name="REG", short_name="REG")
        approve_agency(other_agency, self.superuser)
        other_category = Category.objects.create(
            name="Road",
            kind="infrastructure",
            agency=other_agency,
        )
        report = submit_report(category=other_category, description="Other")
        with self.assertRaises(PermissionDenied):
            change_status(report, "verified", self.staff)

    def test_superuser_can_change_another_agency_report(self):
        other_agency = Agency.objects.create(name="REG", short_name="REG")
        approve_agency(other_agency, self.superuser)
        other_category = Category.objects.create(
            name="Road",
            kind="infrastructure",
            agency=other_agency,
        )
        report = submit_report(category=other_category, description="Other")
        change_status(report, "verified", self.superuser)
        self.assertEqual(report.status, "verified")

    def test_suspended_staff_is_blocked(self):
        approve_agency(self.agency, self.superuser)
        report = self.make_report()
        suspend_agency(self.agency, self.superuser)
        with self.assertRaises(PermissionDenied):
            change_status(report, "verified", self.staff)

    def test_assign_agency_permission_and_status(self):
        approve_agency(self.agency, self.superuser)
        report = self.make_report()
        assign_agency(report, self.agency, self.superuser)
        self.assertEqual(report.agency, self.agency)

        with self.assertRaises(PermissionDenied):
            assign_agency(report, self.agency, self.staff)

        pending_agency = Agency.objects.create(name="REG", short_name="REG")
        with self.assertRaises(ValidationError):
            assign_agency(report, pending_agency, self.superuser)

    def test_allowed_transitions_cover_workflow(self):
        self.assertEqual(
            ALLOWED_TRANSITIONS["verified"],
            ["dispatched", "scheduled"],
        )

    def test_submit_report_is_atomic_when_history_fails(self):
        with patch(
            "reports.services.StatusHistory.objects.create",
            side_effect=RuntimeError("history failure"),
        ):
            with self.assertRaises(RuntimeError):
                self.make_report()
        self.assertEqual(Report.objects.count(), 0)

    def test_change_status_is_atomic_when_history_fails(self):
        report = self.make_report()
        with patch(
            "reports.services.StatusHistory.objects.create",
            side_effect=RuntimeError("history failure"),
        ):
            with self.assertRaises(RuntimeError):
                change_status(report, "verified", self.superuser)
        report.refresh_from_db()
        self.assertEqual(report.status, "submitted")

    def test_coordinate_validation_and_rounding(self):
        latitude, longitude = validate_coordinates("-1.9501234", "30.0501234")
        self.assertEqual(str(latitude), "-1.950123")
        self.assertEqual(str(longitude), "30.050123")

        with self.assertRaises(ValidationError):
            validate_coordinates("-1.95", None)
        with self.assertRaises(ValidationError):
            validate_coordinates("-10", "30")
        with self.assertRaises(ValidationError):
            validate_coordinates("-1.95", "31")

    def test_photo_processing_reencodes_and_strips_gps(self):
        image_bytes = io.BytesIO()
        exif = Image.Exif()
        exif[0x8825] = {
            1: "N",
            2: (1, 2, 3),
            3: "E",
            4: (30, 0, 0),
        }
        Image.new("RGB", (20, 20)).save(
            image_bytes,
            format="JPEG",
            exif=exif,
        )
        uploaded = SimpleUploadedFile(
            "gps.jpg",
            image_bytes.getvalue(),
            content_type="image/jpeg",
        )
        processed = process_photo(uploaded)
        with Image.open(processed) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertIsNone(image.getexif().get(0x8825))

        png_bytes = io.BytesIO()
        Image.new("RGB", (1, 1)).save(png_bytes, format="PNG")
        processed = process_photo(
            SimpleUploadedFile(
                "one.png",
                png_bytes.getvalue(),
                content_type="image/png",
            )
        )
        with Image.open(processed) as image:
            self.assertEqual(image.format, "JPEG")

        with self.assertRaises(ValidationError):
            process_photo(
                SimpleUploadedFile(
                    "fake.jpg",
                    b"not an image",
                    content_type="image/jpeg",
                )
            )
        with self.assertRaises(ValidationError):
            process_photo(
                SimpleUploadedFile(
                    "large.jpg",
                    b"x" * (6 * 1024 * 1024),
                    content_type="image/jpeg",
                )
            )

    def test_route_waiting_reports_assigns_matching_unassigned_reports(self):
        approve_agency(self.agency, self.superuser)
        waiting = self.make_report()
        waiting.agency = None
        waiting.save(update_fields=["agency"])

        other_agency = Agency.objects.create(name="REG", short_name="REG")
        approve_agency(other_agency, self.superuser)
        other_category = Category.objects.create(
            name="Road",
            kind="infrastructure",
            agency=other_agency,
        )
        foreign = submit_report(category=other_category, description="Foreign")

        count = route_waiting_reports(self.agency, self.superuser)
        waiting.refresh_from_db()
        foreign.refresh_from_db()
        self.assertEqual(count, 1)
        self.assertEqual(waiting.agency, self.agency)
        self.assertEqual(foreign.agency, other_agency)


class PublicReportTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.superuser = self.User.objects.create_superuser(
            username="root",
            password="test-password",
        )
        self.agency = Agency.objects.create(name="WASAC", short_name="WASAC")
        approve_agency(self.agency, self.superuser)
        self.category = Category.objects.create(
            name="Water leak",
            kind="infrastructure",
            agency=self.agency,
        )

    def valid_data(self):
        return {
            "category": self.category.pk,
            "description": "Water is leaking near the road.",
            "location_text": "Kimironko",
            "district": "Gasabo",
            "reporter_name": "Jean",
            "reporter_phone": "0780000000",
            "website": "",
        }

    def test_valid_submission_routes_and_writes_history(self):
        response = self.client.post(
            reverse("reports:submit"),
            self.valid_data(),
        )

        report = Report.objects.get()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(report.agency, self.agency)
        self.assertEqual(report.status, "submitted")
        self.assertEqual(report.history.count(), 1)

    def test_django_form_coordinates_are_optional_when_absent(self):
        form = ReportForm(
            data={
                "category": self.category.pk,
                "description": "No coordinates",
                "website": "",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_unknown_status_does_not_crash_tracking_page(self):
        report = submit_report(
            category=self.category,
            description="Legacy",
        )
        Report.objects.filter(pk=report.pk).update(status="legacy")

        response = self.client.get(
            reverse("reports:status", kwargs={"code": report.tracking_code})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["current_index"], -1)

    def test_category_query_preselects_report_category(self):
        response = self.client.get(
            f"{reverse('reports:submit')}?category={self.category.pk}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["form"].initial["category"],
            str(self.category.pk),
        )

    def test_honeypot_creates_nothing(self):
        data = self.valid_data()
        data["website"] = "spam.example"
        response = self.client.post(reverse("reports:submit"), data)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Report.objects.count(), 0)

    def test_non_image_upload_is_rejected(self):
        data = self.valid_data()
        data["photo"] = SimpleUploadedFile(
            "bad.txt",
            b"not an image",
            content_type="text/plain",
        )
        response = self.client.post(reverse("reports:submit"), data)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Report.objects.count(), 0)
        self.assertContains(response, "Upload a valid image")

    def test_oversized_image_is_rejected(self):
        image_bytes = io.BytesIO()
        Image.new("RGB", (1, 1)).save(image_bytes, format="PNG")
        image_bytes.write(b"x" * (5 * 1024 * 1024))
        data = self.valid_data()
        data["photo"] = SimpleUploadedFile(
            "large.png",
            image_bytes.getvalue(),
            content_type="image/png",
        )
        response = self.client.post(reverse("reports:submit"), data)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Report.objects.count(), 0)
        self.assertContains(response, "Photo must be 5 MB or less.")

    def test_session_cooldown_refuses_second_submission(self):
        self.client.post(reverse("reports:submit"), self.valid_data())
        response = self.client.post(reverse("reports:submit"), self.valid_data())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Report.objects.count(), 1)
        self.assertContains(
            response,
            "Please wait 30 seconds before submitting again.",
        )

    def test_unknown_tracking_code_has_friendly_page(self):
        response = self.client.get(
            reverse("reports:status", kwargs={"code": "UMG-NOTFOUND"})
        )
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Report not found", status_code=404)

    def test_tracking_page_hides_private_fields(self):
        report = submit_report(
            category=self.category,
            description="Public description",
            reporter_name="Private Name",
            reporter_phone="0780000000",
        )

        response = self.client.get(
            reverse("reports:status", kwargs={"code": report.tracking_code})
        )
        self.assertContains(response, "Public description")
        self.assertNotContains(response, "Private Name")
        self.assertNotContains(response, "0780000000")

    def test_tracking_page_shows_collection_schedule(self):
        from collection.models import CollectionSchedule, ReportSchedule

        report = submit_report(
            category=self.category,
            description="Waste",
            district="Gasabo",
        )
        report.category.kind = "waste"
        report.category.save(update_fields=["kind"])
        schedule = CollectionSchedule.objects.create(
            agency=self.agency,
            district="Gasabo",
            weekday="tue",
            time_window="06:00-10:00",
        )
        ReportSchedule.objects.create(report=report, schedule=schedule)

        response = self.client.get(
            reverse("reports:status", kwargs={"code": report.tracking_code})
        )
        self.assertContains(response, "Next collection:")
        self.assertContains(response, "Tuesday 06:00-10:00")

    def test_tracking_form_redirects_to_status_page(self):
        report = submit_report(
            category=self.category,
            description="Track me",
        )
        response = self.client.post(
            reverse("reports:track"),
            {"code": report.tracking_code.lower()},
        )
        self.assertRedirects(
            response,
            reverse("reports:status", kwargs={"code": report.tracking_code}),
        )

    def test_landing_page_uses_real_report_counts(self):
        submit_report(category=self.category, description="One")
        report = submit_report(category=self.category, description="Two")
        change_status(report, "verified", self.superuser)
        change_status(report, "dispatched", self.superuser)
        change_status(report, "resolved", self.superuser)

        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.context["report_count"], 2)
        self.assertEqual(response.context["resolved_count"], 1)
