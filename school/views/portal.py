"""Student-facing portal pages."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from ..academic import student_semester_report
from ..models import (
    AcademicTerm,
    Announcement,
    AttendanceRecord,
    Enrollment,
    Grade,
    GradeFeedbackNotification,
)
from .access import calendar_events_for_user, require_portal_student, resolve_academic_term


@login_required
def my_dashboard(request):
    student, resp = require_portal_student(request)
    if resp is not None:
        return resp
    now = timezone.now()
    announcements = (
        Announcement.objects.filter(
            visible_to_students=True,
            visibility=Announcement.Visibility.ALL_STAFF,
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .select_related('author')[:10]
    )
    enrollments = student.enrollments.select_related(
        'section', 'section__subject', 'section__teacher__user'
    )
    recent_grades = (
        Grade.objects.filter(
            enrollment__student=student,
            points__isnull=False,
            assignment__grades_published=True,
        )
        .select_related('assignment', 'enrollment__section', 'enrollment__section__subject')
        .order_by('-updated_at')[:15]
    )
    _summaries, overall_avg, year_reports = student_semester_report(student, student_view=True)
    return render(
        request,
        'school/my_dashboard.html',
        {
            'student': student,
            'announcements': announcements,
            'enrollments': enrollments,
            'recent_grades': recent_grades,
            'overall_avg': overall_avg,
            'year_reports': year_reports,
            'calendar_events': calendar_events_for_user(request.user).order_by('event_date', 'title')[:12],
        },
    )


@login_required
def my_transcript(request):
    student, resp = require_portal_student(request)
    if resp is not None:
        return resp
    term = resolve_academic_term(request.GET.get('term'))
    summaries, overall, year_reports = student_semester_report(student, term=term, student_view=True)
    return render(
        request,
        'school/student_transcript.html',
        {
            'student': student,
            'course_summaries': summaries,
            'overall_avg': overall,
            'year_reports': year_reports,
            'term_filter': term,
            'all_terms': AcademicTerm.objects.all().order_by(
                '-school_year', 'sort_order', '-starts_on'
            ),
            'student_transcript_portal': True,
        },
    )


@login_required
def my_class_detail(request, enrollment_pk):
    student, resp = require_portal_student(request)
    if resp is not None:
        return resp
    enrollment = get_object_or_404(
        Enrollment.objects.select_related('section', 'section__subject', 'section__teacher__user'),
        pk=enrollment_pk,
        student=student,
    )
    section = enrollment.section
    assignments = section.assignments.select_related('term', 'assessment_type').order_by(
        'assessment_type__sort_order',
        '-due_date',
        '-created_at',
    )
    grade_by_asg = {
        g.assignment_id: g
        for g in Grade.objects.filter(enrollment=enrollment).select_related('assignment')
    }
    by_type_key = []
    type_buckets = {}
    for a in assignments:
        key = a.assessment_type_id
        if key not in type_buckets:
            type_buckets[key] = {'assessment_type': a.assessment_type, 'rows': []}
            by_type_key.append(key)
        type_buckets[key]['rows'].append(
            {'assignment': a, 'grade': grade_by_asg.get(a.pk)}
        )
    assignments_by_type = [type_buckets[k] for k in by_type_key]
    attendance = list(
        AttendanceRecord.objects.filter(enrollment=enrollment).order_by('-date')[:90]
    )
    return render(
        request,
        'school/my_class.html',
        {
            'student': student,
            'enrollment': enrollment,
            'section': section,
            'assignments_by_type': assignments_by_type,
            'attendance': attendance,
        },
    )


@login_required
def my_schedule(request):
    student, resp = require_portal_student(request)
    if resp is not None:
        return resp
    enrollments = list(
        student.enrollments.select_related('section', 'section__subject', 'section__teacher__user')
    )
    enrollments.sort(
        key=lambda e: (
            e.section.period is None,
            e.section.period if e.section.period is not None else 999,
            e.section.subject.code,
            e.section.name,
        )
    )
    return render(request, 'school/my_schedule.html', {'student': student, 'enrollments': enrollments})


@login_required
def my_grade_response(request, grade_pk):
    """Student accepts or rejects a published mark; optional comment notifies the teacher."""
    if request.method != 'POST':
        return redirect('school:my_dashboard')
    student, resp = require_portal_student(request)
    if resp is not None:
        return resp
    grade = get_object_or_404(
        Grade.objects.select_related(
            'enrollment',
            'enrollment__section',
            'enrollment__section__teacher__user',
            'assignment',
        ),
        pk=grade_pk,
        enrollment__student=student,
    )
    if not grade.assignment.grades_published or grade.points is None:
        messages.error(request, 'That mark is not open for review yet.')
        return redirect('school:my_class_detail', enrollment_pk=grade.enrollment.pk)
    action = (request.POST.get('action') or '').strip()
    msg = (request.POST.get('student_comment') or '').strip()[:2000]
    teacher_user = grade.enrollment.section.teacher.user
    en_pk = grade.enrollment.pk
    if action == 'accept':
        with transaction.atomic():
            grade.student_acknowledgment = Grade.StudentAcknowledgment.ACCEPTED
            grade.student_comment_to_teacher = msg
            grade.responded_at = timezone.now()
            grade.save(
                update_fields=[
                    'student_acknowledgment',
                    'student_comment_to_teacher',
                    'responded_at',
                    'updated_at',
                ]
            )
            GradeFeedbackNotification.objects.filter(
                grade=grade, is_rejection=True, read=False
            ).update(read=True)
            if msg:
                GradeFeedbackNotification.objects.create(
                    recipient=teacher_user,
                    grade=grade,
                    is_rejection=False,
                    student_message=msg,
                )
        messages.success(request, 'You accepted this mark.')
    elif action == 'reject':
        with transaction.atomic():
            grade.student_acknowledgment = Grade.StudentAcknowledgment.REJECTED
            grade.student_comment_to_teacher = msg
            grade.responded_at = timezone.now()
            grade.save(
                update_fields=[
                    'student_acknowledgment',
                    'student_comment_to_teacher',
                    'responded_at',
                    'updated_at',
                ]
            )
            GradeFeedbackNotification.objects.create(
                recipient=teacher_user,
                grade=grade,
                is_rejection=True,
                student_message=msg,
            )
        messages.success(request, 'Your teacher has been notified about this concern.')
    else:
        messages.error(request, 'Choose accept or reject.')
    return redirect('school:my_class_detail', enrollment_pk=en_pk)
