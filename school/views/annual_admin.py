"""Administrator pages for annual class enrollment and promotion settings."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from ..forms.annual_forms import (
    AcademicClassForm, AnnualEnrollmentForm, AssessmentRuleForm,
    ClassSubjectForm, PromotionRuleForm,
)
from ..annual_results import annual_result
from ..models import AcademicClass, AnnualEnrollment, AssessmentRule, ClassSubject, PromotionRule, TimetableVersion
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
    template_name = 'school/academic_class_list.html'
    page_title = 'Academic classes'
    add_route, edit_route, delete_route = 'school:academic_class_add', 'school:academic_class_edit', 'school:academic_class_delete'

    def get_queryset(self):
        qs = AcademicClass.objects.annotate(
            active_student_count=Count(
                'enrollments', filter=Q(enrollments__status=AnnualEnrollment.Status.ACTIVE), distinct=True
            ),
            subject_count=Count('class_subjects', distinct=True),
        ).prefetch_related('class_subjects__subject')
        year = self.request.GET.get('year')
        grade = self.request.GET.get('grade')
        state = self.request.GET.get('state')
        if year:
            qs = qs.filter(school_year=year)
        if grade:
            qs = qs.filter(grade_level=grade)
        if state == 'active':
            qs = qs.filter(is_active=True)
        elif state == 'archived':
            qs = qs.filter(is_active=False)
        return qs.order_by('-school_year', 'grade_level', 'section_code')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            years=AcademicClass.objects.order_by('-school_year').values_list('school_year', flat=True).distinct(),
            selected_year=self.request.GET.get('year', ''),
            selected_grade=self.request.GET.get('grade', ''),
            selected_state=self.request.GET.get('state', ''),
            grade_choices=AcademicClass._meta.get_field('grade_level').choices,
        )
        return context


class AcademicClassCreateView(AnnualAdminCreateView):
    model, form_class = AcademicClass, AcademicClassForm
    page_title, list_route = 'Create academic class', 'school:academic_class_list'

    def get_success_url(self):
        return reverse('school:academic_class_detail', kwargs={'pk': self.object.pk})


class AcademicClassUpdateView(AnnualAdminUpdateView):
    model, form_class = AcademicClass, AcademicClassForm
    page_title, list_route = 'Edit academic class', 'school:academic_class_list'

    def get_success_url(self):
        return reverse('school:academic_class_detail', kwargs={'pk': self.object.pk})


class AcademicClassDeleteView(AnnualAdminDeleteView):
    model = AcademicClass
    page_title, list_route = 'Delete academic class', 'school:academic_class_list'


@login_required
def academic_class_detail(request, pk):
    if not request.user.is_school_admin:
        raise Http404()
    academic_class = get_object_or_404(
        AcademicClass.objects.prefetch_related('class_subjects__subject', 'class_subjects__teacher__user'),
        pk=pk,
    )
    tab = request.GET.get('tab', 'overview')
    allowed_tabs = {'overview', 'students', 'subjects', 'teachers', 'timetable', 'assessments', 'results'}
    if tab not in allowed_tabs:
        tab = 'overview'
    enrollments = academic_class.enrollments.select_related('student').order_by('status', 'student__last_name', 'student__first_name')
    offerings = list(academic_class.class_subjects.select_related('subject', 'teacher__user').order_by('subject__code'))
    active_enrollment_count = enrollments.filter(status=AnnualEnrollment.Status.ACTIVE).count()
    rules = AssessmentRule.objects.filter(
        class_subject__academic_class=academic_class
    ).select_related('class_subject__subject', 'class_subject__teacher__user', 'term', 'assessment_type')
    rules_by_offering = {offering.pk: [] for offering in offerings}
    for rule in rules:
        rules_by_offering[rule.class_subject_id].append(rule)
    for offering in offerings:
        offering.assessment_rules_for_class = rules_by_offering[offering.pk]
    today = timezone.localdate()
    versions = academic_class.timetable_versions.all()
    current_version = versions.filter(
        state=TimetableVersion.State.PUBLISHED,
        effective_from__lte=today,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=today)).order_by('-effective_from').first()
    results = []
    if tab == 'results':
        results = [
            {'enrollment': enrollment, 'result': annual_result(enrollment, finalized_only=True)}
            for enrollment in enrollments
        ]
    return render(request, 'school/academic_class_detail.html', {
        'academic_class': academic_class,
        'tab': tab,
        'tabs': [
            ('overview', 'Overview'),
            ('students', 'Students'),
            ('subjects', 'Subjects'),
            ('teachers', 'Teachers'),
            ('timetable', 'Timetable'),
            ('assessments', 'Assessments'),
            ('results', 'Results'),
        ],
        'enrollments': enrollments,
        'active_enrollment_count': active_enrollment_count,
        'offerings': offerings,
        'rules': rules,
        'versions': versions,
        'current_version': current_version,
        'results': results,
    })


class ClassSubjectListView(AnnualAdminListView):
    model = ClassSubject
    context_object_name = 'items'
    queryset = ClassSubject.objects.select_related('academic_class', 'subject', 'teacher__user')
    page_title = 'Class subjects and teachers'
    add_route, edit_route, delete_route = 'school:class_subject_add', 'school:class_subject_edit', 'school:class_subject_delete'


class ClassSubjectCreateView(AnnualAdminCreateView):
    model, form_class = ClassSubject, ClassSubjectForm
    page_title, list_route = 'Assign subject and teacher', 'school:class_subject_list'

    def get_initial(self):
        initial = super().get_initial()
        class_id = self.request.GET.get('academic_class')
        if class_id:
            initial['academic_class'] = class_id
        return initial

    def get_success_url(self):
        return reverse('school:academic_class_detail', kwargs={'pk': self.object.academic_class_id})


class ClassSubjectUpdateView(AnnualAdminUpdateView):
    model, form_class = ClassSubject, ClassSubjectForm
    page_title, list_route = 'Edit class subject', 'school:class_subject_list'

    def get_success_url(self):
        return reverse('school:academic_class_detail', kwargs={'pk': self.object.academic_class_id})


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
    page_title, list_route = 'Register student for academic year', 'school:annual_enrollment_list'

    def get_initial(self):
        initial = super().get_initial()
        class_id = self.request.GET.get('academic_class')
        if class_id:
            initial['academic_class'] = class_id
        return initial

    def get_success_url(self):
        return reverse('school:academic_class_detail', kwargs={'pk': self.object.academic_class_id})


class AnnualEnrollmentUpdateView(AnnualAdminUpdateView):
    model, form_class = AnnualEnrollment, AnnualEnrollmentForm
    page_title, list_route = 'Update annual enrollment', 'school:annual_enrollment_list'

    def form_valid(self, form):
        original = AnnualEnrollment.objects.select_related('academic_class', 'student').get(pk=self.object.pk)
        destination = form.cleaned_data['academic_class']
        if destination.pk != original.academic_class_id:
            if original.status != AnnualEnrollment.Status.ACTIVE:
                form.add_error('academic_class', 'Only an active enrollment can be transferred. Preserve historical enrollments as they are.')
                self.object = original
                return self.form_invalid(form)
            if destination.school_year != original.academic_class.school_year:
                form.add_error('academic_class', 'Transfers stay in the same academic year. Promote the student through a new annual enrollment instead.')
                self.object = original
                return self.form_invalid(form)
            if form.cleaned_data['status'] != AnnualEnrollment.Status.ACTIVE:
                form.add_error('status', 'A section transfer creates an active enrollment in the destination class.')
                self.object = original
                return self.form_invalid(form)
            transferred = AnnualEnrollment(
                student=original.student,
                academic_class=destination,
                status=AnnualEnrollment.Status.ACTIVE,
            )
            try:
                with transaction.atomic():
                    original.status = AnnualEnrollment.Status.TRANSFERRED
                    original.save(update_fields=['status'])
                    transferred.full_clean()
                    transferred.save()
            except ValidationError as exc:
                original.refresh_from_db()
                self.object = original
                form.add_error('academic_class', exc)
                return self.form_invalid(form)
            messages.success(self.request, f'Student transferred to {destination}. The previous class enrollment remains in the history.')
            self.object = transferred
            return redirect(self.get_success_url())
        response = super().form_valid(form)
        return response

    def get_success_url(self):
        return reverse('school:academic_class_detail', kwargs={'pk': self.object.academic_class_id})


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
    page_title, list_route = 'Create assessment rule', 'school:assessment_rule_list'

    def get_initial(self):
        initial = super().get_initial()
        class_subject_id = self.request.GET.get('class_subject')
        if class_subject_id:
            initial['class_subject'] = class_subject_id
        return initial

    def get_success_url(self):
        return reverse('school:academic_class_detail', kwargs={'pk': self.object.class_subject.academic_class_id})


class AssessmentRuleUpdateView(AnnualAdminUpdateView):
    model, form_class = AssessmentRule, AssessmentRuleForm
    page_title, list_route = 'Edit assessment rule', 'school:assessment_rule_list'

    def get_success_url(self):
        return reverse('school:academic_class_detail', kwargs={'pk': self.object.class_subject.academic_class_id})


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
