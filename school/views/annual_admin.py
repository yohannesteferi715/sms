"""Administrator pages for annual class enrollment and promotion settings."""

from django.urls import reverse_lazy
from django.urls import reverse
from django.contrib import messages
from django.db.models import ProtectedError
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from ..forms.annual_forms import (
    AcademicClassForm, AnnualEnrollmentForm, AssessmentRuleForm,
    ClassSubjectForm, PromotionRuleForm,
)
from ..models import AcademicClass, AnnualEnrollment, AssessmentRule, ClassSubject, PromotionRule
from .mixins import AdminMixin


class AnnualAdminListView(AdminMixin, ListView):
    template_name = 'school/annual_admin_list.html'
    page_title = ''
    add_route = ''
    edit_route = ''
    delete_route = ''

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(page_title=self.page_title, add_route=self.add_route,
                       edit_route=self.edit_route, delete_route=self.delete_route)
        return context


class AnnualAdminFormContext:
    page_title = ''
    list_route = ''

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(page_title=self.page_title, list_route=self.list_route)
        return context


class AnnualAdminCreateView(AdminMixin, AnnualAdminFormContext, CreateView):
    template_name = 'school/annual_admin_form.html'


class AnnualAdminUpdateView(AdminMixin, AnnualAdminFormContext, UpdateView):
    template_name = 'school/annual_admin_form.html'


class AnnualAdminDeleteView(AdminMixin, DeleteView):
    template_name = 'school/annual_admin_confirm_delete.html'
    page_title = ''
    list_route = ''

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(page_title=self.page_title, list_route=self.list_route)
        return context

    def get_success_url(self):
        return reverse(self.list_route)

    def post(self, request, *args, **kwargs):
        try:
            return super().post(request, *args, **kwargs)
        except ProtectedError:
            messages.error(request, 'This record is part of historical academic records and cannot be deleted.')
            return self.get_success_url_redirect()

    def get_success_url_redirect(self):
        from django.shortcuts import redirect
        return redirect(self.get_success_url())


class AcademicClassListView(AnnualAdminListView):
    model = AcademicClass
    context_object_name = 'items'
    queryset = AcademicClass.objects.prefetch_related('class_subjects__subject', 'enrollments')
    page_title = 'Academic classes'
    add_route, edit_route, delete_route = 'school:academic_class_add', 'school:academic_class_edit', 'school:academic_class_delete'


class AcademicClassCreateView(AnnualAdminCreateView):
    model, form_class = AcademicClass, AcademicClassForm
    success_url = reverse_lazy('school:academic_class_list')
    page_title, list_route = 'Create academic class', 'school:academic_class_list'


class AcademicClassUpdateView(AnnualAdminUpdateView):
    model, form_class = AcademicClass, AcademicClassForm
    success_url = reverse_lazy('school:academic_class_list')
    page_title, list_route = 'Edit academic class', 'school:academic_class_list'


class AcademicClassDeleteView(AnnualAdminDeleteView):
    model = AcademicClass
    page_title, list_route = 'Delete academic class', 'school:academic_class_list'


class ClassSubjectListView(AnnualAdminListView):
    model = ClassSubject
    context_object_name = 'items'
    queryset = ClassSubject.objects.select_related('academic_class', 'subject', 'teacher__user')
    page_title = 'Class subjects and teachers'
    add_route, edit_route, delete_route = 'school:class_subject_add', 'school:class_subject_edit', 'school:class_subject_delete'


class ClassSubjectCreateView(AnnualAdminCreateView):
    model, form_class = ClassSubject, ClassSubjectForm
    success_url = reverse_lazy('school:class_subject_list')
    page_title, list_route = 'Assign subject and teacher', 'school:class_subject_list'


class ClassSubjectUpdateView(AnnualAdminUpdateView):
    model, form_class = ClassSubject, ClassSubjectForm
    success_url = reverse_lazy('school:class_subject_list')
    page_title, list_route = 'Edit class subject', 'school:class_subject_list'


class ClassSubjectDeleteView(AnnualAdminDeleteView):
    model = ClassSubject
    page_title, list_route = 'Delete class subject', 'school:class_subject_list'


class AnnualEnrollmentListView(AnnualAdminListView):
    model = AnnualEnrollment
    context_object_name = 'items'
    queryset = AnnualEnrollment.objects.select_related('student', 'academic_class')
    page_title = 'Annual student enrollments'
    add_route, edit_route, delete_route = 'school:annual_enrollment_add', 'school:annual_enrollment_edit', 'school:annual_enrollment_delete'


class AnnualEnrollmentCreateView(AnnualAdminCreateView):
    model, form_class = AnnualEnrollment, AnnualEnrollmentForm
    success_url = reverse_lazy('school:annual_enrollment_list')
    page_title, list_route = 'Register student for academic year', 'school:annual_enrollment_list'


class AnnualEnrollmentUpdateView(AnnualAdminUpdateView):
    model, form_class = AnnualEnrollment, AnnualEnrollmentForm
    success_url = reverse_lazy('school:annual_enrollment_list')
    page_title, list_route = 'Update annual enrollment', 'school:annual_enrollment_list'


class AnnualEnrollmentDeleteView(AnnualAdminDeleteView):
    model = AnnualEnrollment
    page_title, list_route = 'Remove annual enrollment', 'school:annual_enrollment_list'


class AssessmentRuleListView(AnnualAdminListView):
    model = AssessmentRule
    context_object_name = 'items'
    queryset = AssessmentRule.objects.select_related('class_subject__academic_class', 'class_subject__subject', 'term', 'assessment_type')
    page_title = 'Assessment rules and maximum marks'
    add_route, edit_route, delete_route = 'school:assessment_rule_add', 'school:assessment_rule_edit', 'school:assessment_rule_delete'


class AssessmentRuleCreateView(AnnualAdminCreateView):
    model, form_class = AssessmentRule, AssessmentRuleForm
    success_url = reverse_lazy('school:assessment_rule_list')
    page_title, list_route = 'Create assessment rule', 'school:assessment_rule_list'


class AssessmentRuleUpdateView(AnnualAdminUpdateView):
    model, form_class = AssessmentRule, AssessmentRuleForm
    success_url = reverse_lazy('school:assessment_rule_list')
    page_title, list_route = 'Edit assessment rule', 'school:assessment_rule_list'


class AssessmentRuleDeleteView(AnnualAdminDeleteView):
    model = AssessmentRule
    page_title, list_route = 'Delete assessment rule', 'school:assessment_rule_list'


class PromotionRuleListView(AnnualAdminListView):
    model = PromotionRule
    context_object_name = 'items'
    page_title = 'Annual pass and promotion rules'
    add_route, edit_route, delete_route = 'school:promotion_rule_add', 'school:promotion_rule_edit', 'school:promotion_rule_delete'


class PromotionRuleCreateView(AnnualAdminCreateView):
    model, form_class = PromotionRule, PromotionRuleForm
    success_url = reverse_lazy('school:promotion_rule_list')
    page_title, list_route = 'Create promotion rules', 'school:promotion_rule_list'


class PromotionRuleUpdateView(AnnualAdminUpdateView):
    model, form_class = PromotionRule, PromotionRuleForm
    success_url = reverse_lazy('school:promotion_rule_list')
    page_title, list_route = 'Edit promotion rules', 'school:promotion_rule_list'


class PromotionRuleDeleteView(AnnualAdminDeleteView):
    model = PromotionRule
    page_title, list_route = 'Delete promotion rules', 'school:promotion_rule_list'
