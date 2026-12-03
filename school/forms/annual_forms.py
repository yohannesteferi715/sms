"""Forms for the Grade 1–12 annual academic structure."""

from django import forms

from ..models import AcademicClass, AnnualEnrollment, AssessmentRule, ClassSubject, PromotionRule
from .common import input_class


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', input_class())


class AcademicClassForm(StyledModelForm):
    class Meta:
        model = AcademicClass
        fields = ['school_year', 'grade_level', 'section_code', 'max_students']


class ClassSubjectForm(StyledModelForm):
    class Meta:
        model = ClassSubject
        fields = ['academic_class', 'subject', 'teacher']


class AnnualEnrollmentForm(StyledModelForm):
    class Meta:
        model = AnnualEnrollment
        fields = ['student', 'academic_class', 'status']


class AssessmentRuleForm(StyledModelForm):
    class Meta:
        model = AssessmentRule
        fields = ['class_subject', 'term', 'assessment_type', 'max_points']


class PromotionRuleForm(StyledModelForm):
    class Meta:
        model = PromotionRule
        fields = ['school_year', 'minimum_annual_average', 'minimum_subject_average', 'maximum_failed_subjects']
