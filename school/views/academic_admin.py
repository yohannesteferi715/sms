"""Academic terms and student groups (administrators)."""

from django.contrib import messages
from django.db.models import Count, ProtectedError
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
