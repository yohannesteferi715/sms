"""Academic terms and student groups (administrators)."""

import re
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, ProtectedError
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from ..forms import AcademicTermForm, AssessmentTypeForm, StudentGroupForm, StudentGroupTypeForm
from ..models import AcademicTerm, AssessmentType, StudentGroup, StudentGroupType
from .mixins import AdminMixin


class _ProtectedDeleteMixin:
    protected_error_message = 'Cannot delete this item because other records still reference it.'

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, self.protected_error_message)
            return redirect(self.get_success_url())


class AcademicTermListView(AdminMixin, ListView):
    model = AcademicTerm
    template_name = 'school/term_list.html'
    context_object_name = 'terms'


class AcademicTermCreateView(AdminMixin, CreateView):
    model = AcademicTerm
    form_class = AcademicTermForm
    template_name = 'school/term_form.html'
    success_url = reverse_lazy('school:term_list')


class AcademicTermUpdateView(AdminMixin, UpdateView):
    model = AcademicTerm
    form_class = AcademicTermForm
    template_name = 'school/term_form.html'
    success_url = reverse_lazy('school:term_list')


class AcademicTermDeleteView(AdminMixin, DeleteView):
    model = AcademicTerm
    template_name = 'school/term_confirm_delete.html'
    success_url = reverse_lazy('school:term_list')


def _default_semester_dates(school_year):
    """Return sensible (sem1_start, sem1_end, sem2_start, sem2_end) defaults."""
    m = re.search(r'\b(19\d{2}|20\d{2}|21\d{2})\b', school_year)
    yr = int(m.group(1)) if m else date.today().year
    return (
        date(yr, 9, 11),
        date(yr + 1, 1, 31),
        date(yr + 1, 2, 1),
        date(yr + 1, 6, 30),
    )


@login_required
def term_setup_semesters(request):
    """Create standard 1st Semester and 2nd Semester records for a school year."""
    if not request.user.is_school_admin:
        raise Http404()
    if request.method != 'POST':
        return redirect('school:term_list')
    school_year = (request.POST.get('school_year') or '').strip()[:32]
    if not school_year:
        messages.error(request, 'Enter a school year (e.g. 2025–2026).')
        return redirect('school:term_list')

    s1_start, s1_end, s2_start, s2_end = _default_semester_dates(school_year)
    has_current = AcademicTerm.objects.filter(school_year=school_year, is_current=True).exists()
    created_names = []
    for name, starts_on, ends_on, sort_order, is_cur in (
        ('1st Semester', s1_start, s1_end, 1, not has_current),
        ('2nd Semester', s2_start, s2_end, 2, False),
    ):
        _, created = AcademicTerm.objects.get_or_create(
            school_year=school_year,
            name=name,
            defaults={
                'starts_on': starts_on,
                'ends_on': ends_on,
                'sort_order': sort_order,
                'is_current': is_cur,
            },
        )
        if created:
            created_names.append(name)
    if created_names:
        messages.success(
            request,
            f'Created {", ".join(created_names)} for {school_year}.',
        )
    else:
        messages.info(request, f'1st Semester and 2nd Semester already exist for {school_year}.')
    return redirect('school:term_list')


class AssessmentTypeListView(AdminMixin, ListView):
    model = AssessmentType
    template_name = 'school/assessment_type_list.html'
    context_object_name = 'assessment_types'


class AssessmentTypeCreateView(AdminMixin, CreateView):
    model = AssessmentType
    form_class = AssessmentTypeForm
    template_name = 'school/assessment_type_form.html'
    success_url = reverse_lazy('school:assessment_type_list')


class AssessmentTypeUpdateView(AdminMixin, UpdateView):
    model = AssessmentType
    form_class = AssessmentTypeForm
    template_name = 'school/assessment_type_form.html'
    success_url = reverse_lazy('school:assessment_type_list')


class AssessmentTypeDeleteView(AdminMixin, _ProtectedDeleteMixin, DeleteView):
    model = AssessmentType
    template_name = 'school/assessment_type_confirm_delete.html'
    success_url = reverse_lazy('school:assessment_type_list')
    protected_error_message = 'Cannot delete this assessment type because assignments still use it.'


class StudentGroupTypeListView(AdminMixin, ListView):
    model = StudentGroupType
    template_name = 'school/student_group_type_list.html'
    context_object_name = 'group_types'


class StudentGroupTypeCreateView(AdminMixin, CreateView):
    model = StudentGroupType
    form_class = StudentGroupTypeForm
    template_name = 'school/student_group_type_form.html'
    success_url = reverse_lazy('school:student_group_type_list')


class StudentGroupTypeUpdateView(AdminMixin, UpdateView):
    model = StudentGroupType
    form_class = StudentGroupTypeForm
    template_name = 'school/student_group_type_form.html'
    success_url = reverse_lazy('school:student_group_type_list')


class StudentGroupTypeDeleteView(AdminMixin, _ProtectedDeleteMixin, DeleteView):
    model = StudentGroupType
    template_name = 'school/student_group_type_confirm_delete.html'
    success_url = reverse_lazy('school:student_group_type_list')
    protected_error_message = 'Cannot delete this group type because student groups still use it.'


class StudentGroupListView(AdminMixin, ListView):
    model = StudentGroup
    template_name = 'school/student_group_list.html'
    context_object_name = 'groups'

    def get_queryset(self):
        return (
            StudentGroup.objects.select_related('group_type')
            .annotate(member_count=Count('students'))
            .order_by('-school_year', 'group_type__sort_order', 'name')
        )


class StudentGroupDetailView(AdminMixin, DetailView):
    model = StudentGroup
    template_name = 'school/student_group_detail.html'
    context_object_name = 'group'

    def get_queryset(self):
        return StudentGroup.objects.select_related('group_type').prefetch_related(
            'students',
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['members'] = self.object.students.all().order_by('last_name', 'first_name')
        return ctx


class StudentGroupCreateView(AdminMixin, CreateView):
    model = StudentGroup
    form_class = StudentGroupForm
    template_name = 'school/student_group_form.html'
    success_url = reverse_lazy('school:student_group_list')

    def form_valid(self, form):
        messages.success(self.request, 'Student group saved.')
        return super().form_valid(form)


class StudentGroupUpdateView(AdminMixin, UpdateView):
    model = StudentGroup
    form_class = StudentGroupForm
    template_name = 'school/student_group_form.html'
    success_url = reverse_lazy('school:student_group_list')

    def form_valid(self, form):
        messages.success(self.request, 'Student group updated.')
        return super().form_valid(form)


class StudentGroupDeleteView(AdminMixin, DeleteView):
    model = StudentGroup
    template_name = 'school/student_group_confirm_delete.html'
    success_url = reverse_lazy('school:student_group_list')
