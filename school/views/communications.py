"""Announcements and discipline records."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.http import Http404
from django.urls import reverse
from django.utils import timezone
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from ..forms import AnnouncementForm, DisciplineRecordForm
from ..models import Announcement, DisciplineRecord
from .mixins import AdminMixin, StaffMixin


class AnnouncementListView(StaffMixin, ListView):
    model = Announcement
    template_name = 'school/announcement_list.html'
    context_object_name = 'announcements'
    paginate_by = 15

    def get_queryset(self):
        now = timezone.now()
        qs = Announcement.objects.filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        if not self.request.user.is_school_admin:
            qs = qs.filter(visibility=Announcement.Visibility.ALL_STAFF)
        return qs.select_related('author')


class AnnouncementDetailView(LoginRequiredMixin, DetailView):
    model = Announcement
    template_name = 'school/announcement_detail.html'
    context_object_name = 'announcement'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        now = timezone.now()
        if obj.expires_at and obj.expires_at <= now:
            raise Http404()
        user = self.request.user
        if user.is_school_admin:
            return obj
        if obj.visibility == Announcement.Visibility.ADMIN_ONLY:
            raise Http404()
        if user.is_student_user:
            if not obj.visible_to_students:
                raise Http404()
            return obj
        return obj


class AnnouncementCreateView(AdminMixin, CreateView):
    model = Announcement
    form_class = AnnouncementForm
    template_name = 'school/announcement_form.html'

    def form_valid(self, form):
        form.instance.author = self.request.user
        messages.success(self.request, 'Announcement published.')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('school:announcement_detail', kwargs={'pk': self.object.pk})


class DisciplineRecordListView(AdminMixin, ListView):
    model = DisciplineRecord
    template_name = 'school/incident_list.html'
    context_object_name = 'incidents'
    paginate_by = 20

    def get_queryset(self):
        qs = DisciplineRecord.objects.select_related('student', 'recorded_by', 'related_section')
        if self.request.GET.get('resolved') == '1':
            qs = qs.filter(resolved=True)
        elif self.request.GET.get('resolved') == '0':
            qs = qs.filter(resolved=False)
        q = self.request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(
                Q(student__first_name__icontains=q)
                | Q(student__last_name__icontains=q)
                | Q(student__student_id__icontains=q)
                | Q(title__icontains=q)
            )
        return qs


class DisciplineRecordDetailView(AdminMixin, DetailView):
    model = DisciplineRecord
    template_name = 'school/incident_detail.html'
    context_object_name = 'incident'


class DisciplineRecordCreateView(AdminMixin, CreateView):
    model = DisciplineRecord
    form_class = DisciplineRecordForm
    template_name = 'school/incident_form.html'

    def get_initial(self):
        initial = super().get_initial()
        spk = self.request.GET.get('student')
        if spk:
            initial['student'] = spk
        return initial

    def form_valid(self, form):
        form.instance.recorded_by = self.request.user
        messages.success(self.request, 'Incident recorded.')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('school:incident_detail', kwargs={'pk': self.object.pk})


class DisciplineRecordUpdateView(AdminMixin, UpdateView):
    model = DisciplineRecord
    form_class = DisciplineRecordForm
    template_name = 'school/incident_form.html'

    def get_success_url(self):
        return reverse('school:incident_detail', kwargs={'pk': self.object.pk})
