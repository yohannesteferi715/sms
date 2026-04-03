"""Course subjects (staff read; admin write)."""

from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from ..forms import SubjectForm
from ..models import Subject
from .access import sections_for_user
from .mixins import AdminMixin, StaffMixin


class SubjectListView(StaffMixin, ListView):
    model = Subject
    template_name = 'school/subject_list.html'
    context_object_name = 'subjects'


class SubjectDetailView(StaffMixin, DetailView):
    model = Subject
    template_name = 'school/subject_detail.html'
    context_object_name = 'subject'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['sections'] = sections_for_user(self.request.user).filter(subject=self.object)
        return ctx


class SubjectCreateView(AdminMixin, CreateView):
    model = Subject
    form_class = SubjectForm
    template_name = 'school/subject_form.html'
    success_url = reverse_lazy('school:subject_list')


class SubjectUpdateView(AdminMixin, UpdateView):
    model = Subject
    form_class = SubjectForm
    template_name = 'school/subject_form.html'
    success_url = reverse_lazy('school:subject_list')


class SubjectDeleteView(AdminMixin, DeleteView):
    model = Subject
    template_name = 'school/subject_confirm_delete.html'
    success_url = reverse_lazy('school:subject_list')
