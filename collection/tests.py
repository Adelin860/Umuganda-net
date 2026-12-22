from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile
from agencies.models import Agency
from agencies.services import approve_agency
from reports.services import change_status, submit_report

from .models import CollectionSchedule, ReportSchedule
from .services import schedule_waste_report


class CollectionScheduleTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.superuser = self.User.objects.create_superuser(
            username="root",
            password="test-password",
        )
        self.agency = Agency.objects.create(name="Sanitation", short_name="SAN")
        approve_agency(self.agency, self.superuser)
        self.category = self.agency.categories.create(
            name="Waste bin",
            kind="waste",
        )
        self.staff = self.User.objects.create_user(
            username="san_ops",
            password="test-password",
        )
        Profile.objects.create(user=self.staff, agency=self.agency)

    def make_schedule(self, **overrides):
        data = {
            "agency": self.agency,
            "district": "Gasabo",
            "weekday": "tue",
            "time_window": "06:00-10:00",
            "active": True,
        }
        data.update(overrides)
        return CollectionSchedule.objects.create(**data)

    def test_schedule_waste_report_creates_link(self):
        report = submit_report(
            category=self.category,
            description="Waste",
            district="Gasabo",
        )
        schedule = self.make_schedule()
        change_status(report, "verified", self.staff)

        schedule_waste_report(report, schedule, self.staff)

        report.refresh_from_db()
        self.assertEqual(report.status, "scheduled")
        self.assertEqual(
            ReportSchedule.objects.get(report=report).schedule,
            schedule,
        )

    def test_schedule_must_match_agency_and_district(self):
        report = submit_report(
            category=self.category,
            description="Waste",
            district="Gasabo",
        )
        wrong_district = self.make_schedule(district="Kicukiro")

        with self.assertRaises(ValidationError):
            schedule_waste_report(report, wrong_district, self.staff)

        report.refresh_from_db()
        self.assertEqual(report.status, "submitted")

    def test_inactive_schedule_is_rejected(self):
        report = submit_report(
            category=self.category,
            description="Waste",
            district="Gasabo",
        )
        schedule = self.make_schedule(active=False)

        with self.assertRaises(ValidationError):
            schedule_waste_report(report, schedule, self.staff)

    def test_public_schedules_lists_only_active(self):
        self.make_schedule()
        self.make_schedule(
            district="Kicukiro",
            active=False,
        )

        response = self.client.get(reverse("collection:public_schedules"))
        self.assertContains(response, "Gasabo")
        self.assertEqual(
            [schedule.district for schedule in response.context["schedules"]],
            ["Gasabo"],
        )

    def test_public_schedule_filters_by_district_and_day(self):
        self.make_schedule()
        self.make_schedule(
            district="Kicukiro",
            weekday="wed",
        )

        response = self.client.get(
            f"{reverse('collection:public_schedules')}?district=Kicukiro&day=wed"
        )
        self.assertContains(response, "Kicukiro")
        self.assertEqual(
            [schedule.district for schedule in response.context["schedules"]],
            ["Kicukiro"],
        )

    def test_public_schedule_status_toggle(self):
        self.make_schedule()
        self.make_schedule(
            district="Kicukiro",
            active=False,
        )

        active = self.client.get(
            f"{reverse('collection:public_schedules')}?status=active"
        )
        inactive = self.client.get(
            f"{reverse('collection:public_schedules')}?status=inactive"
        )
        all_schedules = self.client.get(
            f"{reverse('collection:public_schedules')}?status=all"
        )

        self.assertEqual(
            [schedule.district for schedule in active.context["schedules"]],
            ["Gasabo"],
        )
        self.assertEqual(
            [schedule.district for schedule in inactive.context["schedules"]],
            ["Kicukiro"],
        )
        self.assertEqual(
            len(all_schedules.context["schedules"]),
            2,
        )

    def test_staff_can_create_schedule_for_own_agency(self):
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("collection:schedule_create"),
            {
                "district": "Gasabo",
                "weekday": "tue",
                "time_window": "06:00-10:00",
                "notes": "",
                "active": "on",
            },
        )

        schedule = CollectionSchedule.objects.get()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(schedule.agency, self.agency)

    def test_superuser_schedule_list_shows_all_agencies(self):
        self.make_schedule()
        other = Agency.objects.create(name="REG", short_name="REG")
        CollectionSchedule.objects.create(
            agency=other,
            district="Nyarugenge",
            weekday="wed",
            time_window="08:00-12:00",
        )
        self.client.force_login(self.superuser)

        response = self.client.get(reverse("collection:schedule_list"))
        self.assertContains(response, "SAN")
        self.assertContains(response, "REG")
