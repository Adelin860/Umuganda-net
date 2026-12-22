from django import forms

from collection.models import CollectionSchedule
from reports.forms import StatusForm


class ScheduleStatusForm(StatusForm):
    schedule = forms.ModelChoiceField(
        queryset=CollectionSchedule.objects.none(),
        required=False,
        label="Collection schedule",
    )

    def __init__(self, *args, report=None, **kwargs):
        super().__init__(
            *args,
            report=report,
            schedule_queryset=CollectionSchedule.objects.none(),
            **kwargs,
        )
        if report and report.category.kind == "waste":
            self.fields["schedule"].queryset = CollectionSchedule.objects.filter(
                agency=report.agency,
                district=report.district,
                active=True,
            )
        else:
            self.fields.pop("schedule")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("status") == "scheduled" and not cleaned.get("schedule"):
            raise forms.ValidationError(
                "Choose a collection schedule for this waste report."
            )
        return cleaned
