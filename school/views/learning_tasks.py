from datetime import date
from decimal import Decimal
import textwrap
import unicodedata

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from ..forms.learning_forms import AnnualLearningTaskForm, LearningTaskSubmissionForm
from ..models import (
    AnnualEnrollment, AnnualLearningTask, AssessmentMark, LearningTaskSubmission,
    AcademicTerm, ClassSubject, StudentTaskNotification,
)
from ..annual_results import annual_result
from .access import require_portal_student


def _teacher_offerings(user):
    if user.is_school_admin:
        return ClassSubject.objects.select_related('academic_class', 'subject', 'teacher__user')
    try:
        return ClassSubject.objects.filter(teacher=user.teacher_profile).select_related('academic_class', 'subject')
    except ObjectDoesNotExist:
        return ClassSubject.objects.none()


def _notify_enrolled_students(task, kind):
    enrollments = AnnualEnrollment.objects.filter(
        academic_class=task.class_subject.academic_class,
        status=AnnualEnrollment.Status.ACTIVE,
    )
    StudentTaskNotification.objects.bulk_create([
        StudentTaskNotification(enrollment=enrollment, task=task, kind=kind)
        for enrollment in enrollments
    ], ignore_conflicts=True)


@login_required
def teacher_task_list(request):
    if request.user.is_student_user:
        raise Http404()
    offerings = _teacher_offerings(request.user)
    tasks = AnnualLearningTask.objects.filter(class_subject__in=offerings).select_related('class_subject__academic_class', 'class_subject__subject')
    form = AnnualLearningTaskForm(request.POST or None, request.FILES or None, offerings=offerings)
    if request.method == 'POST' and form.is_valid():
        task = form.save(commit=False)
        if task.class_subject_id not in offerings.values_list('pk', flat=True):
            raise Http404()
        task.created_by = request.user
        try:
            task.full_clean()
            task.save()
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            if task.published:
                _notify_enrolled_students(task, StudentTaskNotification.Kind.PUBLISHED)
            messages.success(request, 'Assignment or homework saved.')
            return redirect('school:teacher_task_list')
    return render(request, 'school/teacher_task_list.html', {'tasks': tasks, 'form': form})


@login_required
def teacher_task_edit(request, pk):
    if request.user.is_student_user:
        raise Http404()
    task = get_object_or_404(AnnualLearningTask.objects.filter(class_subject__in=_teacher_offerings(request.user)), pk=pk)
    if not request.user.is_school_admin and task.created_by_id != request.user.pk:
        raise Http404()
    form = AnnualLearningTaskForm(request.POST or None, request.FILES or None, instance=task, offerings=_teacher_offerings(request.user))
    if request.method == 'POST' and form.is_valid():
        was_published = task.published
        updated = form.save(commit=False)
        if updated.class_subject_id not in _teacher_offerings(request.user).values_list('pk', flat=True):
            raise Http404()
        updated.full_clean()
        updated.save()
        if updated.published and not was_published:
            _notify_enrolled_students(updated, StudentTaskNotification.Kind.PUBLISHED)
        messages.success(request, 'Assignment or homework updated.')
        return redirect('school:teacher_task_list')
    return render(request, 'school/learning_task_form.html', {'form': form, 'task': task})


@login_required
def teacher_task_delete(request, pk):
    if request.user.is_student_user:
        raise Http404()
    task = get_object_or_404(AnnualLearningTask.objects.filter(class_subject__in=_teacher_offerings(request.user)), pk=pk)
    if not request.user.is_school_admin and task.created_by_id != request.user.pk:
        raise Http404()
    if request.method == 'POST':
        if task.submissions.exists():
            messages.error(request, 'This task has submissions and must be retained as part of the academic record.')
            return redirect('school:teacher_task_list')
        task.delete()
        messages.success(request, 'Assignment or homework deleted.')
        return redirect('school:teacher_task_list')
    return render(request, 'school/annual_admin_confirm_delete.html', {'object': task, 'page_title': 'Delete assignment or homework', 'list_route': 'school:teacher_task_list'})


@login_required
def student_learning_tasks(request, kind):
    student, response = require_portal_student(request)
    if response is not None:
        return response
    if kind not in dict(AnnualLearningTask.Kind.choices):
        raise Http404()
    enrollments = list(AnnualEnrollment.objects.filter(student=student).select_related('academic_class'))
    year = request.GET.get('year')
    eligible = [e for e in enrollments if not year or e.academic_class.school_year == year]
    class_ids = [e.academic_class_id for e in eligible]
    tasks = list(AnnualLearningTask.objects.filter(
        class_subject__academic_class_id__in=class_ids,
        kind=kind,
        published=True,
    ).select_related('class_subject__subject', 'class_subject__teacher__user', 'class_subject__academic_class', 'term').order_by('-assigned_on'))
    term_id = request.GET.get('term')
    if term_id:
        tasks = [task for task in tasks if str(task.term_id or '') == term_id]
    enrollment_by_class = {e.academic_class_id: e for e in eligible}
    submissions = {s.task_id: s for s in LearningTaskSubmission.objects.filter(enrollment__in=eligible)}
    approaching = [task for task in tasks if task.due_date and 0 <= (task.due_date - date.today()).days <= 2 and task.pk not in submissions]
    for task in approaching:
        enrollment = enrollment_by_class.get(task.class_subject.academic_class_id)
        if enrollment:
            StudentTaskNotification.objects.get_or_create(enrollment=enrollment, task=task, kind=StudentTaskNotification.Kind.DEADLINE)
    rows = []
    for task in tasks:
        submission = submissions.get(task.pk)
        status = 'New'
        if submission:
            status = submission.get_status_display()
        elif task.due_date and task.due_date < date.today():
            status = 'Overdue'
        elif task.assigned_on < date.today():
            status = 'Pending'
        rows.append({'task': task, 'submission': submission, 'enrollment': enrollment_by_class[task.class_subject.academic_class_id], 'status': status})
    years = sorted({e.academic_class.school_year for e in enrollments}, reverse=True)
    terms = AcademicTerm.objects.filter(school_year__in=years).order_by('-school_year', 'sort_order')
    notifications = StudentTaskNotification.objects.filter(enrollment__in=eligible, read=False).select_related('task')[:10]
    return render(request, 'school/student_learning_tasks.html', {
        'kind': kind, 'rows': rows, 'years': years, 'selected_year': year,
        'title': 'Homework' if kind == AnnualLearningTask.Kind.HOMEWORK else 'Assignments',
        'notifications': notifications,
        'terms': terms, 'selected_term': term_id,
    })


@login_required
def student_task_detail(request, pk):
    student, response = require_portal_student(request)
    if response is not None:
        return response
    task = get_object_or_404(AnnualLearningTask.objects.select_related('class_subject__academic_class', 'class_subject__subject', 'class_subject__teacher__user'), pk=pk, published=True)
    enrollment = get_object_or_404(AnnualEnrollment, student=student, academic_class=task.class_subject.academic_class)
    submission = LearningTaskSubmission.objects.filter(task=task, enrollment=enrollment).first()
    form = LearningTaskSubmissionForm(request.POST or None, request.FILES or None, instance=submission)
    if request.method == 'POST':
        if not task.allow_submission:
            raise Http404()
        if form.is_valid():
            submission = form.save(commit=False)
            submission.task, submission.enrollment = task, enrollment
            submission.status = LearningTaskSubmission.Status.SUBMITTED
            submission.full_clean()
            submission.save()
            messages.success(request, 'Your work has been submitted.')
            return redirect('school:student_task_detail', pk=task.pk)
    return render(request, 'school/student_task_detail.html', {'task': task, 'submission': submission, 'form': form})


@login_required
def student_results(request):
    student, response = require_portal_student(request)
    if response is not None:
        return response
    enrollments = list(AnnualEnrollment.objects.filter(student=student).select_related('academic_class').order_by('-academic_class__school_year'))
    selected_id = request.GET.get('enrollment')
    selected = next((e for e in enrollments if str(e.pk) == selected_id), None)
    if selected is None:
        selected = next((e for e in enrollments if e.status == AnnualEnrollment.Status.ACTIVE), enrollments[0] if enrollments else None)
    result = annual_result(selected) if selected else None
    return render(request, 'school/student_annual_results.html', {
        'student': student, 'enrollments': enrollments,
        'selected_enrollment': selected, 'annual_results': result,
    })


@login_required
def student_history(request):
    student, response = require_portal_student(request)
    if response is not None:
        return response
    enrollments = AnnualEnrollment.objects.filter(student=student).select_related('academic_class').prefetch_related('academic_class__class_subjects__subject').order_by('-academic_class__school_year')
    return render(request, 'school/student_annual_history.html', {'student': student, 'enrollments': enrollments})


def _result_pdf(lines, school_mark=False):
    """Create a small dependency-free, multi-page PDF using standard Helvetica."""
    safe_lines = []
    for line in lines:
        ascii_line = unicodedata.normalize('NFKD', str(line)).encode('ascii', 'ignore').decode('ascii')
        safe_lines.extend(textwrap.wrap(ascii_line, width=92) or [''])
    pages = [safe_lines[i:i + 48] for i in range(0, len(safe_lines), 48)] or [[]]
    objects = [b'']
    objects.append(b'<< /Type /Catalog /Pages 2 0 R >>')
    kids = ' '.join(f'{3 + i*2} 0 R' for i in range(len(pages)))
    objects.append(f'<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>'.encode())
    for page_index, page_lines in enumerate(pages):
        page_id, content_id = 3 + page_index*2, 4 + page_index*2
        commands = []
        if school_mark and page_index == 0:
            commands.extend(['q', '0.12 0.22 0.55 rg', '548 746 36 30 re f', 'Q', 'BT', '/F1 11 Tf', '556 756 Td', '(RH) Tj', 'ET'])
        commands.extend(['BT', '/F1 10 Tf', '50 760 Td', '14 TL'])
        for line in page_lines:
            escaped = line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
            commands.append(f'({escaped}) Tj T*')
        commands.append('ET')
        stream = '\n'.join(commands).encode('ascii')
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 {3 + len(pages)*2} 0 R >> >> /Contents {content_id} 0 R >>'.encode())
        objects.append(b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream')
    font_id = 3 + len(pages)*2
    objects.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    output = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for index, obj in enumerate(objects[1:], start=1):
        offsets.append(len(output))
        output.extend(f'{index} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(output)
    output.extend(f'xref\n0 {len(objects)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:
        output.extend(f'{offset:010d} 00000 n \n'.encode())
    output.extend(f'trailer\n<< /Size {len(objects)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode())
    return bytes(output)


@login_required
def student_result_pdf(request, enrollment_pk):
    student, response = require_portal_student(request)
    if response is not None:
        return response
    enrollment = get_object_or_404(AnnualEnrollment.objects.select_related('academic_class'), pk=enrollment_pk, student=student)
    result = annual_result(enrollment)
    school_name = 'Riverside High School'
    lines = [
        'RH  |  RIVERSIDE HIGH SCHOOL', 'ACADEMIC RESULT REPORT', '',
        f'Student: {student.full_name}  |  Student ID: {student.student_id}',
        f'Academic year: {enrollment.academic_class.school_year}',
        f'Grade and section: Grade {enrollment.academic_class.grade_level}{enrollment.academic_class.section_code}',
        f'Generated: {date.today().isoformat()}', '',
    ]
    for row in result['rows']:
        lines.append(f"SUBJECT: {row['class_subject'].subject.name}")
        for semester in row['semesters']:
            total = f"{semester['total']:.1f}%" if semester['total'] is not None else 'Pending'
            lines.append(f"  {semester['term'].name}: Total {total}")
            for assessment in semester['assessments']:
                mark = assessment['points'] if assessment['points'] is not None else 'Pending'
                lines.append(f"    {assessment['assessment_type'].name}: {mark} / {assessment['max_points']}")
        annual = f"{row['annual_average']:.1f}%" if row['annual_average'] is not None else 'Pending'
        lines.append(f"  Annual subject average: {annual}")
        lines.append('')
    overall = f"{result['overall_average']:.1f}%" if result['overall_average'] is not None else 'Pending'
    decision = result['status'] or 'Not finalized'
    lines.extend([f'OVERALL ANNUAL AVERAGE: {overall}', f'ANNUAL STATUS: {decision}', '', school_name])
    pdf = _result_pdf(lines)
    output = HttpResponse(pdf, content_type='application/pdf')
    output['Content-Disposition'] = f'attachment; filename="result-{student.student_id}-{enrollment.academic_class.school_year}.pdf"'
    return output


@login_required
def teacher_task_submissions(request, pk):
    if request.user.is_student_user:
        raise Http404()
    task = get_object_or_404(AnnualLearningTask.objects.filter(class_subject__in=_teacher_offerings(request.user)), pk=pk)
    if not request.user.is_school_admin and task.created_by_id != request.user.pk:
        raise Http404()
    submissions = task.submissions.select_related('enrollment__student').all()
    if request.method == 'POST':
        sub = get_object_or_404(submissions, pk=request.POST.get('submission'))
        sub.points = request.POST.get('points') or None
        sub.feedback = (request.POST.get('feedback') or '').strip()
        sub.status = LearningTaskSubmission.Status.COMPLETED
        sub.full_clean()
        sub.save()
        if task.assessment_rule_id and sub.points is not None:
            mark, _ = AssessmentMark.objects.get_or_create(enrollment=sub.enrollment, assessment_rule=task.assessment_rule)
            mark.points = sub.points
            mark.full_clean()
            mark.save()
        StudentTaskNotification.objects.update_or_create(
            enrollment=sub.enrollment, task=task,
            kind=StudentTaskNotification.Kind.GRADED,
            defaults={'read': False},
        )
        messages.success(request, 'Submission graded and completed.')
        return redirect('school:teacher_task_submissions', pk=task.pk)
    return render(request, 'school/teacher_task_submissions.html', {'task': task, 'submissions': submissions})


@login_required
def submission_download(request, pk):
    submission = get_object_or_404(
        LearningTaskSubmission.objects.select_related(
            'enrollment__student', 'task__class_subject',
        ), pk=pk,
    )
    if request.user.is_student_user:
        student, response = require_portal_student(request)
        if response is not None:
            return response
        if submission.enrollment.student_id != student.pk:
            raise Http404()
    elif not request.user.is_school_admin:
        if submission.task.class_subject_id not in _teacher_offerings(request.user).values_list('pk', flat=True):
            raise Http404()
    if not submission.attachment:
        raise Http404()
    return FileResponse(submission.attachment.open('rb'), as_attachment=True, filename=submission.attachment.name.rsplit('/', 1)[-1])
