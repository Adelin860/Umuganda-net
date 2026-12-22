from django import forms

from agencies.models import Agency

from .models import CollectionSchedule


class ScheduleForm(forms.ModelForm):
    class Meta:
        model = CollectionSchedule
        fields = [
            "agency",
            "district",
            "weekday",
            "time_window",
            "notes",
            "active",
        ]

    def __init__(self, *args, is_superuser=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not is_superuser:
            self.fields.pop("agency")
        else:
            self.fields["agency"].queryset = Agency.objects.filter(
                status="approved"
            )
