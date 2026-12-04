from django import forms

from ..models import SchoolPeriod, TimetableEntry, TimetableVersion
from .common import CHECKBOX_CLASS, input_class


class SchoolPeriodForm(forms.ModelForm):
    class Meta:
        model = SchoolPeriod
        fields = ['name', 'starts_at', 'ends_at', 'kind', 'display_order', 'is_active']
        widgets = {
            'starts_at': forms.TimeInput(attrs={'type': 'time'}),
            'ends_at': forms.TimeInput(attrs={'type': 'time'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', CHECKBOX_CLASS)
            else:
                field.widget.attrs.setdefault('class', input_class())


class TimetableEntryForm(forms.ModelForm):
    class Meta:
        model = TimetableEntry
        fields = ['weekday', 'period', 'class_subject', 'room']

    def __init__(self, *args, version, **kwargs):
        super().__init__(*args, **kwargs)
        self.version = version
        self.fields['period'].queryset = version.periods.filter(kind='teaching').order_by('display_order')
        self.fields['class_subject'].queryset = version.academic_class.class_subjects.select_related(
            'subject', 'teacher__user'
        ).order_by('subject__code')
        self.fields['class_subject'].label_from_instance = lambda offering: (
            f'{offering.subject.code} · {offering.subject.name} — {offering.teacher}'
        )
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', input_class())

    def clean(self):
        cleaned = super().clean()
        self.instance.version = self.version
        return cleaned


class TimetableVersionDatesForm(forms.ModelForm):
    class Meta:
        model = TimetableVersion
        fields = ['effective_from', 'effective_to']
        widgets = {
            'effective_from': forms.DateInput(attrs={'type': 'date'}),
            'effective_to': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', input_class())
