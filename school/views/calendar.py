"""School calendar CRUD (administrators)."""

from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from ..forms import SchoolCalendarEventForm
from ..models import SchoolCalendarEvent
from .mixins import AdminMixin


class SchoolCalendarEventListView(AdminMixin, ListView):
    model = SchoolCalendarEvent
    template_name = 'school/calendar_event_list.html'
    context_object_name = 'events'
    paginate_by = 40

    def get_queryset(self):
        return SchoolCalendarEvent.objects.all().order_by('-event_date', '-created_at')


class SchoolCalendarEventCreateView(AdminMixin, CreateView):
    model = SchoolCalendarEvent
    form_class = SchoolCalendarEventForm
    template_name = 'school/calendar_event_form.html'
    success_url = reverse_lazy('school:calendar_event_list')

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)


class SchoolCalendarEventUpdateView(AdminMixin, UpdateView):
    model = SchoolCalendarEvent
    form_class = SchoolCalendarEventForm
    template_name = 'school/calendar_event_form.html'
    success_url = reverse_lazy('school:calendar_event_list')


class SchoolCalendarEventDeleteView(AdminMixin, DeleteView):
    model = SchoolCalendarEvent
    template_name = 'school/calendar_event_confirm_delete.html'
    success_url = reverse_lazy('school:calendar_event_list')
