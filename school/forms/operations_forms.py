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
from .common import apply_widget_styles


class SchoolCalendarEventForm(forms.ModelForm):
    class Meta:
        model = SchoolCalendarEvent
        fields = ['title', 'body', 'event_date', 'audience']
        widgets = {'event_date': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_widget_styles(self)


class AssessmentTypeForm(forms.ModelForm):
    class Meta:
        model = AssessmentType
        fields = ['name', 'sort_order']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_widget_styles(self)


class AcademicTermForm(forms.ModelForm):
    class Meta:
        model = AcademicTerm
        fields = ['name', 'school_year', 'starts_on', 'ends_on', 'sort_order', 'is_current']
        widgets = {
            'name': forms.TextInput(
                attrs={'list': 'ethiopian-semester-options', 'placeholder': '1st Semester or 2nd Semester'}
            ),
            'school_year': forms.TextInput(attrs={'placeholder': 'e.g. 2025–2026'}),
            'starts_on': forms.DateInput(attrs={'type': 'date'}),
            'ends_on': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_widget_styles(self)


class StudentGroupTypeForm(forms.ModelForm):
    class Meta:
        model = StudentGroupType
        fields = ['name', 'description', 'sort_order']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_widget_styles(self)


class StudentGroupForm(forms.ModelForm):
    class Meta:
        model = StudentGroup
        fields = ['name', 'group_type', 'school_year', 'students', 'notes']
        widgets = {
            'students': forms.SelectMultiple(
                attrs={
                    'class': (
                        'w-full min-h-[200px] rounded-lg border border-slate-200 px-3.5 py-2 shadow-xs '
                        'focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 bg-white'
                    ),
                    'size': '12',
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['students'].queryset = Student.objects.all().order_by('last_name', 'first_name')
        self.fields['students'].required = False
        apply_widget_styles(self, skip_fields=('students',))


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ['title', 'body', 'visibility', 'visible_to_students', 'pinned', 'expires_at']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['expires_at'].required = False
        apply_widget_styles(self, textarea_min_h='min-h-[120px]')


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
        apply_widget_styles(self)
