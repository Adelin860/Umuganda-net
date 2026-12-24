from django.core.exceptions import ValidationError
from django.db import transaction

from reports.services import change_status

from .models import ReportSchedule


# transaction.atomic rolls back the status change if linking fails.
@transaction.atomic
def schedule_waste_report(report, schedule, user):
    if not schedule.active:
        raise ValidationError("Choose an active collection schedule.")
    if schedule.agency_id != report.agency_id:
        raise ValidationError("The schedule must belong to the report's agency.")
    if schedule.district != report.district:
        raise ValidationError("The schedule must match the report's district.")

    change_status(
        report,
        "scheduled",
        user,
        schedule=schedule,
    )
    # update_or_create keeps one schedule link per report.
    ReportSchedule.objects.update_or_create(
        report=report,
        defaults={"schedule": schedule},
    )
    return report


def public_schedules(district="", weekday=""):
    from .models import CollectionSchedule

    schedules = CollectionSchedule.objects.filter(
        active=True
    ).select_related("agency")
    if district:
        schedules = schedules.filter(district__icontains=district)
    if weekday:
        schedules = schedules.filter(weekday=weekday)
    return schedules
