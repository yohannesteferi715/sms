"""Forms for the Grade 1–12 annual academic structure."""

from django import forms

from ..models import AcademicClass, AnnualEnrollment, AssessmentRule, ClassSubject, PromotionRule, Student
from .common import CHECKBOX_CLASS, input_class


def _model_pk(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', input_class())


class AcademicClassForm(StyledModelForm):
    class Meta:
        model = AcademicClass
        fields = ['school_year', 'grade_level', 'section_code', 'max_students', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['is_active'].widget.attrs['class'] = CHECKBOX_CLASS
        self.fields['section_code'].label = 'Section name'


class ClassSubjectForm(StyledModelForm):
    class Meta:
        model = ClassSubject
        fields = ['academic_class', 'subject', 'teacher']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        class_id = _model_pk(self.data.get('academic_class') or self.initial.get('academic_class'))
        if class_id:
            academic_class = AcademicClass.objects.filter(pk=class_id).first()
            if academic_class:
                self.initial.setdefault('academic_class', academic_class.pk)
                self.fields['academic_class'].queryset = AcademicClass.objects.filter(pk=academic_class.pk)


class AnnualEnrollmentForm(StyledModelForm):
    class Meta:
        model = AnnualEnrollment
        fields = ['student', 'academic_class', 'status']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        class_id = _model_pk(self.data.get('academic_class') or self.initial.get('academic_class'))
        academic_class = AcademicClass.objects.filter(pk=class_id).first() if class_id else None
        if academic_class and not self.instance.pk:
            self.initial.setdefault('academic_class', academic_class.pk)
            already_enrolled = AnnualEnrollment.objects.filter(
                academic_class__school_year=academic_class.school_year,
                status=AnnualEnrollment.Status.ACTIVE,
            ).values_list('student_id', flat=True)
            self.fields['student'].queryset = Student.objects.filter(
                grade_level=academic_class.grade_level
            ).exclude(pk__in=already_enrolled)


class AssessmentRuleForm(StyledModelForm):
    class Meta:
        model = AssessmentRule
        fields = ['class_subject', 'term', 'assessment_type', 'max_points']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        class_subject_id = _model_pk(self.data.get('class_subject') or self.initial.get('class_subject'))
        if class_subject_id:
            class_subject = ClassSubject.objects.filter(pk=class_subject_id).first()
            if class_subject:
                self.initial.setdefault('class_subject', class_subject.pk)
                self.fields['class_subject'].queryset = ClassSubject.objects.filter(pk=class_subject.pk)
                self.fields['term'].queryset = self.fields['term'].queryset.filter(
                    school_year=class_subject.academic_class.school_year
                )


class PromotionRuleForm(StyledModelForm):
    class Meta:
        model = PromotionRule
        fields = ['school_year', 'minimum_annual_average', 'minimum_subject_average', 'maximum_failed_subjects']
