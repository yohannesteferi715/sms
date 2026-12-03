"""Class sections, enrollment, and attendance."""

import csv
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from ..forms import AssignmentForm, ClassSectionForm, EnrollmentForm
from ..models import AttendanceRecord, ClassSection, Enrollment
from .access import ensure_staff_not_student, section_detail_context, sections_for_user
from .mixins import AdminMixin, StaffMixin


class SectionListView(StaffMixin, ListView):
    model = ClassSection
    template_name = 'school/section_list.html'
    context_object_name = 'sections'

    def get_queryset(self):
        return sections_for_user(self.request.user).annotate(enrolled=Count('enrollments'))


class SectionDetailView(StaffMixin, DetailView):
    model = ClassSection
    template_name = 'school/section_detail.html'
    context_object_name = 'section'

    def get_queryset(self):
        return sections_for_user(self.request.user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(section_detail_context(self.object, raw_term=self.request.GET.get('term')))
        return ctx


class SectionCreateView(AdminMixin, CreateView):
    model = ClassSection
    form_class = ClassSectionForm
    template_name = 'school/section_form.html'
    success_url = reverse_lazy('school:section_list')


class SectionUpdateView(AdminMixin, UpdateView):
    model = ClassSection
    form_class = ClassSectionForm
    template_name = 'school/section_form.html'
    success_url = reverse_lazy('school:section_list')


class SectionDeleteView(AdminMixin, DeleteView):
    model = ClassSection
    template_name = 'school/section_confirm_delete.html'
    success_url = reverse_lazy('school:section_list')


@login_required
def section_enroll(request, pk):
    ensure_staff_not_student(request)
    section = get_object_or_404(sections_for_user(request.user), pk=pk)
    if not request.user.is_school_admin:
        messages.error(request, 'Only administrators can enroll students.')
        return redirect('school:section_detail', pk=pk)
    if request.method == 'POST':
        form = EnrollmentForm(request.POST, section=section)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, 'Student enrolled.')
                return redirect('school:section_detail', pk=pk)
            except IntegrityError:
                form.add_error('student', 'This student is already enrolled in this section.')
        return render(
            request,
            'school/section_detail.html',
            section_detail_context(section, form, raw_term=request.GET.get('term')),
        )
    return redirect('school:section_detail', pk=pk)


@login_required
def enrollment_delete(request, pk):
    ensure_staff_not_student(request)
    enrollment = get_object_or_404(Enrollment.objects.select_related('section'), pk=pk)
    section_pk = enrollment.section_id
    if not request.user.is_school_admin:
        raise Http404()
    if request.method == 'POST':
        enrollment.delete()
        messages.success(request, 'Enrollment removed.')
    return redirect('school:section_detail', pk=section_pk)


@login_required
def section_attendance(request, pk):
    ensure_staff_not_student(request)
    section = get_object_or_404(sections_for_user(request.user), pk=pk)
    d = request.GET.get('date') or date.today().isoformat()
    try:
        attendance_date = date.fromisoformat(d)
    except ValueError:
        attendance_date = date.today()

    enrollments = list(section.enrollments.select_related('student'))

    if request.method == 'POST':
        if attendance_date > date.today():
            messages.error(request, 'Attendance cannot be recorded for a future date.')
            return redirect(f'{request.path}?date={attendance_date.isoformat()}')

        mark_all = request.POST.get('mark_all')
        valid_statuses = dict(AttendanceRecord.Status.choices)
        if mark_all and mark_all in valid_statuses:
            with transaction.atomic():
                for en in enrollments:
                    AttendanceRecord.objects.update_or_create(
                        enrollment=en,
                        date=attendance_date,
                        defaults={
                            'status': mark_all,
                            'recorded_by': request.user,
                        },
                    )
            messages.success(
                request, f'All students marked {valid_statuses[mark_all].lower()} for {attendance_date}.'
            )
            return redirect(f'{request.path}?date={attendance_date.isoformat()}')
        with transaction.atomic():
            for en in enrollments:
                status = request.POST.get(f'status_{en.pk}', AttendanceRecord.Status.PRESENT)
                note = request.POST.get(f'note_{en.pk}', '').strip()
                if status not in valid_statuses:
                    status = AttendanceRecord.Status.PRESENT
                AttendanceRecord.objects.update_or_create(
                    enrollment=en,
                    date=attendance_date,
                    defaults={
                        'status': status,
                        'note': note[:200],
                        'recorded_by': request.user,
                    },
                )
        messages.success(request, f'Attendance saved for {attendance_date}.')
        return redirect(f'{request.path}?date={attendance_date.isoformat()}')

    existing = {
        r.enrollment_id: r
        for r in AttendanceRecord.objects.filter(
            enrollment__section=section, date=attendance_date
        )
    }
    rows = []
    for en in enrollments:
        rec = existing.get(en.pk)
        rows.append(
            {
                'enrollment': en,
                'status': rec.status if rec else AttendanceRecord.Status.PRESENT,
                'note': rec.note if rec else '',
            }
        )

    return render(
        request,
        'school/section_attendance.html',
        {
            'section': section,
            'attendance_date': attendance_date,
            'rows': rows,
            'status_choices': AttendanceRecord.Status.choices,
        },
    )


@login_required
def section_assignments(request, pk):
    ensure_staff_not_student(request)
    section = get_object_or_404(sections_for_user(request.user), pk=pk)
    if request.method == 'POST':
        form = AssignmentForm(request.POST, request.FILES, section=section)
        if form.is_valid():
            a = form.save(commit=False)
            a.section = section
            a.save()
            messages.success(request, 'Assignment created.')
            return redirect('school:section_assignments', pk=pk)
    else:
        form = AssignmentForm(section=section)
    return render(
        request,
        'school/section_assignments.html',
        {
            'section': section,
            'assignments': section.assignments.select_related('term', 'assessment_type'),
            'form': form,
        },
    )


@login_required
def section_roster_csv(request, pk):
    ensure_staff_not_student(request)
    section = get_object_or_404(sections_for_user(request.user), pk=pk)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="roster_section_{section.pk}.csv"'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow(
        ['student_id', 'last_name', 'first_name', 'grade_level', 'email', 'guardian_name', 'guardian_phone']
    )
    for e in section.enrollments.select_related('student').order_by('student__last_name', 'student__first_name'):
        s = e.student
        writer.writerow(
            [
                s.student_id,
                s.last_name,
                s.first_name,
                s.get_grade_level_display(),
                s.email,
                s.guardian_name,
                s.guardian_phone,
            ]
        )
    return response
