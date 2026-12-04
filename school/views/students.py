"""Student roster, portal account setup, and exports (administrators)."""

import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from ..academic import student_semester_report
from ..forms import StudentAdminCreateForm, StudentForm, StudentPortalAccountForm
from ..models import AnnualEnrollment, OfficialResultRoster, OfficialStudentResult, Student, User
from .access import ensure_staff_not_student
from .mixins import AdminMixin


def _delete_student_portal_user(user_obj):
    """Delete a student-only portal User safely without failing on ProtectedError."""
    if not user_obj or not user_obj.is_student_user or user_obj.is_superuser or user_obj.is_staff:
        return False
    try:
        user_obj.delete()
        return True
    except ProtectedError:
        return False


@login_required
def student_portal_setup(request, pk):
    if not request.user.is_school_admin:
        raise Http404()
    student = get_object_or_404(Student, pk=pk)
    if request.method == 'POST' and request.POST.get('action') == 'disable_portal':
        if student.user_id:
            with transaction.atomic():
                user_obj = student.user
                student.user = None
                student.save(update_fields=['user'])
                _delete_student_portal_user(user_obj)
            messages.success(request, 'Student portal access removed.')
        return redirect('school:student_detail', pk=pk)
    if student.user_id:
        return render(
            request,
            'school/student_portal_setup.html',
            {'student': student, 'has_portal': True},
        )
    if request.method == 'POST':
        form = StudentPortalAccountForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            portal_user = User.objects.create_user(
                username=d['username'],
                password=d['password1'],
                first_name=student.first_name,
                last_name=student.last_name,
                email=student.email or '',
                role=User.Role.STUDENT,
                is_staff=False,
            )
            student.user = portal_user
            student.save(update_fields=['user'])
            messages.success(
                request,
                'This student can now sign in with the username and password you set.',
            )
            return redirect('school:student_detail', pk=pk)
    else:
        form = StudentPortalAccountForm()
    return render(
        request,
        'school/student_portal_setup.html',
        {'student': student, 'has_portal': False, 'form': form},
    )


class StudentListView(AdminMixin, ListView):
    model = Student
    template_name = 'school/student_list.html'
    context_object_name = 'students'
    paginate_by = 25

    def get_queryset(self):
        q = self.request.GET.get('q', '').strip()
        qs = Student.objects.all()
        if q:
            qs = qs.filter(
                Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(student_id__icontains=q)
                | Q(email__icontains=q)
            )
        return qs


class StudentDetailView(AdminMixin, DetailView):
    model = Student
    template_name = 'school/student_detail.html'
    context_object_name = 'student'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['enrollments'] = (
            self.object.enrollments.select_related('section', 'section__subject', 'section__teacher__user')
        )
        _summaries, overall_avg, year_reports = student_semester_report(self.object, student_view=False)
        ctx['overall_avg'] = overall_avg
        ctx['year_reports'] = year_reports
        ctx['discipline_records'] = self.object.discipline_records.select_related(
            'related_section', 'recorded_by'
        )[:12]
        ctx['open_incident_count'] = self.object.discipline_records.filter(resolved=False).count()
        ctx['student_groups'] = (
            self.object.student_groups.select_related('group_type')
            .order_by('school_year', 'group_type__sort_order', 'name')
        )
        return ctx


class StudentTranscriptView(AdminMixin, DetailView):
    model = Student
    template_name = 'school/admin_student_transcript.html'
    context_object_name = 'student'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        results = OfficialStudentResult.objects.filter(
            enrollment__student=self.object,
            roster__result_type=OfficialResultRoster.ResultType.ANNUAL,
            roster__published=True,
        ).select_related('roster__academic_class', 'enrollment').order_by('-roster__generated_at')
        latest_by_class = {}
        for result in results:
            latest_by_class.setdefault(result.roster.academic_class_id, result)
        ctx['official_records'] = sorted(
            latest_by_class.values(),
            key=lambda result: result.roster.academic_class.school_year,
        )
        return ctx


class StudentCreateView(AdminMixin, CreateView):
    model = Student
    form_class = StudentAdminCreateForm
    template_name = 'school/student_form.html'
    success_url = reverse_lazy('school:student_list')

    def form_valid(self, form):
        d = form.cleaned_data
        with transaction.atomic():
            student = form.save(commit=False)
            portal_user = User.objects.create_user(
                username=d['portal_username'],
                password=d['password1'],
                email=student.email or '',
                first_name=student.first_name,
                last_name=student.last_name,
                role=User.Role.STUDENT,
                is_staff=False,
            )
            student.user = portal_user
            student.save()
            if d.get('academic_class'):
                annual_enrollment = AnnualEnrollment(
                    student=student,
                    academic_class=d['academic_class'],
                    status=AnnualEnrollment.Status.ACTIVE,
                )
                annual_enrollment.full_clean()
                annual_enrollment.save()
        messages.success(
            self.request,
            f'Student registered with ID {student.student_id}. Their portal account is active; they can sign in using the username and password entered during registration.',
        )
        return redirect(self.success_url)


class StudentUpdateView(AdminMixin, UpdateView):
    model = Student
    form_class = StudentForm
    template_name = 'school/student_form.html'
    success_url = reverse_lazy('school:student_list')

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
            if self.object.user_id:
                u = self.object.user
                u.first_name = self.object.first_name
                u.last_name = self.object.last_name
                u.email = self.object.email or ''
                u.save(update_fields=['first_name', 'last_name', 'email'])
            return response


class StudentDeleteView(AdminMixin, DeleteView):
    model = Student
    template_name = 'school/student_confirm_delete.html'
    success_url = reverse_lazy('school:student_list')

    def form_valid(self, form):
        with transaction.atomic():
            portal_user = self.object.user
            response = super().form_valid(form)
            _delete_student_portal_user(portal_user)
            return response


@login_required
def student_list_csv(request):
    ensure_staff_not_student(request)
    if not request.user.is_school_admin:
        raise Http404()
    q = request.GET.get('q', '').strip()
    qs = Student.objects.all().order_by('last_name', 'first_name')
    if q:
        qs = qs.filter(
            Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(student_id__icontains=q)
            | Q(email__icontains=q)
        )
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="students.csv"'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow(
        [
            'student_id',
            'last_name',
            'first_name',
            'grade_level',
            'email',
            'date_of_birth',
            'enrollment_date',
            'guardian_name',
            'guardian_phone',
        ]
    )
    for s in qs:
        writer.writerow(
            [
                s.student_id,
                s.last_name,
                s.first_name,
                s.get_grade_level_display(),
                s.email,
                s.date_of_birth or '',
                s.enrollment_date or '',
                s.guardian_name,
                s.guardian_phone,
            ]
        )
    return response
