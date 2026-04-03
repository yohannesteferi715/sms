from django import forms

from ..models import (
    AcademicTerm,
    Announcement,
    AssessmentType,
    DisciplineRecord,
    SchoolCalendarEvent,
    Student,
    StudentGroup,
    StudentGroupType,
)
from .common import input_class


class SchoolCalendarEventForm(forms.ModelForm):
    class Meta:
        model = SchoolCalendarEvent
        fields = ['title', 'body', 'event_date', 'audience']
        widgets = {'event_date': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if not hasattr(field.widget, 'attrs'):
                continue
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault('class', input_class() + ' min-h-[100px]')
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs['class'] = (
                    'w-full rounded-lg border border-slate-300 px-3 py-2 shadow-sm '
                    'focus:border-teal-500 focus:outline-none focus:ring-1 focus:ring-teal-500 bg-white'
                )
            else:
                field.widget.attrs.setdefault('class', input_class())


class AssessmentTypeForm(forms.ModelForm):
    class Meta:
        model = AssessmentType
        fields = ['name', 'sort_order']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if hasattr(field.widget, 'attrs'):
                field.widget.attrs.setdefault('class', input_class())


class AcademicTermForm(forms.ModelForm):
    class Meta:
        model = AcademicTerm
        fields = ['name', 'school_year', 'starts_on', 'ends_on', 'sort_order', 'is_current']
        widgets = {
            'starts_on': forms.DateInput(attrs={'type': 'date'}),
            'ends_on': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if hasattr(field.widget, 'attrs'):
                field.widget.attrs.setdefault('class', input_class())
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'h-4 w-4 rounded border-slate-300 text-teal-600')


class StudentGroupTypeForm(forms.ModelForm):
    class Meta:
        model = StudentGroupType
        fields = ['name', 'description', 'sort_order']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if hasattr(field.widget, 'attrs'):
                field.widget.attrs.setdefault('class', input_class())
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault('class', input_class() + ' min-h-[100px]')


class StudentGroupForm(forms.ModelForm):
    class Meta:
        model = StudentGroup
        fields = ['name', 'group_type', 'school_year', 'students', 'notes']
        widgets = {
            'students': forms.SelectMultiple(
                attrs={
                    'class': (
                        'w-full min-h-[200px] rounded-lg border border-slate-300 px-3 py-2 shadow-sm '
                        'focus:border-teal-500 focus:outline-none focus:ring-1 focus:ring-teal-500 bg-white'
                    ),
                    'size': '12',
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['students'].queryset = Student.objects.all().order_by('last_name', 'first_name')
        self.fields['students'].required = False
        for name, field in self.fields.items():
            if name == 'students':
                continue
            if hasattr(field.widget, 'attrs'):
                field.widget.attrs.setdefault('class', input_class())
            if isinstance(field.widget, forms.Select):
                field.widget.attrs['class'] = (
                    'w-full rounded-lg border border-slate-300 px-3 py-2 shadow-sm '
                    'focus:border-teal-500 focus:outline-none focus:ring-1 focus:ring-teal-500 bg-white'
                )
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault('class', input_class() + ' min-h-[100px]')


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ['title', 'body', 'visibility', 'visible_to_students', 'pinned', 'expires_at']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['expires_at'].required = False
        self.fields['body'].widget.attrs.setdefault('class', input_class() + ' min-h-[120px]')
        for name, field in self.fields.items():
            if name == 'body':
                continue
            if hasattr(field.widget, 'attrs'):
                field.widget.attrs.setdefault('class', input_class())
            if isinstance(field.widget, forms.Select):
                field.widget.attrs['class'] = (
                    'w-full rounded-lg border border-slate-300 px-3 py-2 shadow-sm '
                    'focus:border-teal-500 focus:outline-none focus:ring-1 focus:ring-teal-500 bg-white'
                )
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'h-4 w-4 rounded border-slate-300 text-teal-600')


class DisciplineRecordForm(forms.ModelForm):
    class Meta:
        model = DisciplineRecord
        fields = [
            'student',
            'related_section',
            'occurred_on',
            'category',
            'severity',
            'title',
            'narrative',
            'action_taken',
            'resolved',
        ]
        widgets = {'occurred_on': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if hasattr(field.widget, 'attrs'):
                field.widget.attrs.setdefault('class', input_class())
            if isinstance(field.widget, forms.Select):
                field.widget.attrs['class'] = (
                    'w-full rounded-lg border border-slate-300 px-3 py-2 shadow-sm '
                    'focus:border-teal-500 focus:outline-none focus:ring-1 focus:ring-teal-500 bg-white'
                )
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault('class', input_class() + ' min-h-[100px]')
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'h-4 w-4 rounded border-slate-300 text-teal-600')
