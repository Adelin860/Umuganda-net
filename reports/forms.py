from django import forms
from django.core.exceptions import ValidationError

from agencies.models import Category

from .services import (
    ALLOWED_TRANSITIONS,
    process_photo,
    validate_coordinates,
)
from .models import Report


class ReportForm(forms.ModelForm):
    category = forms.ModelChoiceField(
        queryset=Category.objects.none(),
        empty_label="Choose a category",
    )
    website = forms.CharField(
        required=False,
        widget=forms.HiddenInput,
    )

    class Meta:
        model = Report
        fields = [
            "category",
            "description",
            "photo",
            "latitude",
            "longitude",
            "location_text",
            "district",
            "reporter_name",
            "reporter_phone",
        ]
        widgets = {
            "latitude": forms.HiddenInput,
            "longitude": forms.HiddenInput,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        categories = Category.objects.filter(
            agency__status="approved"
        ).order_by("kind", "name")
        self.fields["category"].queryset = categories

        grouped_choices = [("", "Choose a category")]
        for kind, label in Category.KIND_CHOICES:
            kind_choices = [
                (category.pk, category.name)
                for category in categories
                if category.kind == kind
            ]
            if kind_choices:
                grouped_choices.append((label, kind_choices))
        self.fields["category"].choices = grouped_choices

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        return process_photo(photo)

    def clean(self):
        cleaned = super().clean()
        latitude = cleaned.get("latitude")
        longitude = cleaned.get("longitude")
        try:
            latitude, longitude = validate_coordinates(latitude, longitude)
        except ValidationError as error:
            self.add_error(None, error)
        else:
            cleaned["latitude"] = latitude
            cleaned["longitude"] = longitude
        return cleaned


class TrackingCodeForm(forms.Form):
    code = forms.CharField(
        max_length=20,
        label="Tracking code",
    )

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class StatusForm(forms.Form):
    status = forms.ChoiceField()
    note = forms.CharField(required=False, widget=forms.Textarea)
    schedule = forms.ModelChoiceField(
        queryset=Report.objects.none(),
        required=False,
        label="Collection schedule",
    )

    def __init__(
        self,
        *args,
        report=None,
        schedule_queryset=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        choices = ALLOWED_TRANSITIONS.get(report.status, []) if report else []
        self.fields["status"].choices = [
            (status, status.title()) for status in choices
        ]
        if schedule_queryset is not None:
            self.fields["schedule"].queryset = schedule_queryset
        else:
            self.fields.pop("schedule")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("status") == "scheduled" and not cleaned.get("schedule"):
            raise forms.ValidationError(
                "Choose a collection schedule for this waste report."
            )
        return cleaned
