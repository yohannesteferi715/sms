from django import forms

from ..models import (
    AcademicTerm,
    AssessmentType,
    Assignment,
    ClassSection,
    Enrollment,
    Student,
    Subject,
)
from .common import input_class


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ['code', 'name', 'description']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if hasattr(field.widget, 'attrs'):
                field.widget.attrs.setdefault('class', input_class())


class ClassSectionForm(forms.ModelForm):
    class Meta:
        model = ClassSection
        fields = [
            'subject',
            'teacher',
            'name',
            'homeroom_section',
            'room',
            'period',
            'school_year',
            'max_students',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if hasattr(field.widget, 'attrs'):
                field.widget.attrs.setdefault(
                    'class',
                    'w-full rounded-lg border border-slate-200 px-3.5 py-2 shadow-xs focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 bg-white'
                    if name in ('subject', 'teacher')
                    else input_class(),
                )


class EnrollmentForm(forms.ModelForm):
    class Meta:
        model = Enrollment
        fields = ['student']

    def __init__(self, *args, section=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.section = section
        self.fields['student'].widget.attrs.setdefault(
            'class',
            'w-full rounded-lg border border-slate-200 px-3.5 py-2 shadow-xs focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 bg-white',
        )
        if section:
            enrolled = section.enrollments.values_list('student_id', flat=True)
            self.fields['student'].queryset = Student.objects.exclude(id__in=enrolled)

    def clean(self):
        cleaned = super().clean()
        if self.section and cleaned.get('student'):
            if Enrollment.objects.filter(section=self.section, student=cleaned['student']).exists():
                self.add_error('student', 'This student is already enrolled in this section.')
            elif self.section.enrollments.count() >= self.section.max_students:
                self.add_error(
                    None,
                    f'This section has reached its maximum capacity ({self.section.max_students} students).',
                )
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.section:
            obj.section = self.section
        if commit:
            obj.save()
        return obj


class AssignmentForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = [
            'title',
            'description',
            'handout',
            'assessment_type',
            'term',
            'max_points',
            'due_date',
            'grades_published',
        ]
        widgets = {
            'due_date': forms.DateInput(attrs={'type': 'date'}),
            'handout': forms.ClearableFileInput(),
        }

    def __init__(self, *args, section=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.section = section
        if section:
            self.fields['term'].queryset = AcademicTerm.objects.filter(
                school_year=section.school_year
            ).order_by('sort_order', 'starts_on')
        else:
            self.fields['term'].queryset = AcademicTerm.objects.all().order_by(
                'school_year', 'sort_order', 'starts_on'
            )
        self.fields['term'].empty_label = '— Year-long / not tied to a term —'
        self.fields['assessment_type'].queryset = AssessmentType.objects.all().order_by(
            'sort_order', 'name'
        )
        self.fields['assessment_type'].empty_label = None
        for name, field in self.fields.items():
            if not hasattr(field.widget, 'attrs'):
                continue
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault(
                    'class',
                    'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500',
                )
                continue
            if isinstance(field.widget, forms.ClearableFileInput):
                field.widget.attrs.setdefault('class', input_class())
                continue
            field.widget.attrs.setdefault('class', input_class())
            if isinstance(field.widget, forms.Select):
                field.widget.attrs['class'] = (
                    'w-full rounded-lg border border-slate-200 px-3.5 py-2 shadow-xs '
                    'focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 bg-white'
                )

    def clean(self):
        if self.section and not self.instance.section_id:
            self.instance.section = self.section
        return super().clean()
