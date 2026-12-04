"""Student-facing portal pages."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from ..academic import letter_grade, student_semester_report
from ..annual_results import STANDARD_COMPONENTS
from ..models import (
    AcademicTerm,
    Announcement,
    AnnualEnrollment,
    AssessmentMark,
    AssessmentRule,
    AssessmentType,
    Assignment,
    AttendanceRecord,
    Enrollment,
    Grade,
    GradeFeedbackNotification,
    ClassSubject,
    OfficialResultRoster,
    OfficialStudentResult,
    StudentSemesterReview,
)
from .access import calendar_events_for_user, require_portal_student, resolve_academic_term


def _build_portal_semester_panels(student, enrollments, year_reports):
    """Build SSR + JSON-friendly semester breakdown datasets for the student portal."""
    if not year_reports:
        return None, [], {}
    primary = year_reports[0]
    terms = primary['terms']
    courses = primary['course_rows']
    grade_counts_by_term = {}
    for g in (
        Grade.objects.filter(
            enrollment__in=enrollments,
            points__isnull=False,
            assignment__grades_published=True,
        )
        .select_related('assignment')
    ):
        key = (g.enrollment_id, g.assignment.term_id)
        grade_counts_by_term[key] = grade_counts_by_term.get(key, 0) + 1

    panels = []
    # 1. Full Year / All Semesters combined (average across courses)
    panels.append(
        {
            'key': 'all',
            'label': f'All Semesters ({primary["school_year"]})',
            'short_label': 'Full Year',
            'avg': primary['year_overall'],
            'rows': [
                {
                    'no': idx + 1,
                    'subject_name': r['enrollment'].section.subject.name,
                    'subject_code': r['enrollment'].section.subject.code,
                    'section_name': r['enrollment'].section.name,
                    'url': f'/my/class/{r["enrollment"].pk}/',
                    'col1': round(r['term_cells'][0], 1) if len(r['term_cells']) > 0 and r['term_cells'][0] is not None else None,
                    'col2': round(r['term_cells'][1], 1) if len(r['term_cells']) > 1 and r['term_cells'][1] is not None else None,
                    'total': round(r['course_pct'], 1) if r['course_pct'] is not None else None,
                    'grade': r['letter'],
                }
                for idx, r in enumerate(courses)
            ],
        }
    )
    # 2. Individual semester panels (1st Semester, 2nd Semester, etc.)
    for t_idx, term_obj in enumerate(terms):
        t_rows = []
        for idx, r in enumerate(courses):
            val = r['term_cells'][t_idx] if t_idx < len(r['term_cells']) else None
            en_id = r['enrollment'].pk
            t_rows.append(
                {
                    'no': idx + 1,
                    'subject_name': r['enrollment'].section.subject.name,
                    'subject_code': r['enrollment'].section.subject.code,
                    'section_name': r['enrollment'].section.name,
                    'url': f'/my/class/{en_id}/',
                    'graded_items': grade_counts_by_term.get((en_id, term_obj.pk), 0),
                    'total': round(val, 1) if val is not None else None,
                    'grade': letter_grade(val),
                }
            )
        t_avg = primary['term_averages'][t_idx] if t_idx < len(primary['term_averages']) else None
        panels.append(
            {
                'key': str(term_obj.pk),
                'label': term_obj.name,
                'short_label': term_obj.name,
                'avg': t_avg,
                'rows': t_rows,
            }
        )
    panel_map = {p['key']: p for p in panels}
    return primary, panels, panel_map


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
    enrollments = list(
        student.enrollments.select_related('section', 'section__subject', 'section__teacher__user')
    )
    en_by_section = {e.section_id: e for e in enrollments}
    recent_grades = list(
        Grade.objects.filter(
            enrollment__student=student,
            points__isnull=False,
            assignment__grades_published=True,
        )
        .select_related('assignment', 'enrollment__section', 'enrollment__section__subject')
        .order_by('-updated_at')[:15]
    )
    asg_list = list(
        Assignment.objects.filter(section_id__in=en_by_section.keys())
        .select_related('section', 'section__subject', 'assessment_type', 'term')
        .order_by('-due_date', '-created_at')[:6]
    )
    grade_by_asg = {
        g.assignment_id: g
        for g in Grade.objects.filter(
            enrollment__in=enrollments,
            assignment_id__in=[a.pk for a in asg_list],
        )
    }
    recent_assignments = []
    for a in asg_list:
        en = en_by_section.get(a.section_id)
        g = grade_by_asg.get(a.pk)
        is_graded = bool(g and g.points is not None and a.grades_published)
        recent_assignments.append(
            {
                'assignment': a,
                'enrollment': en,
                'grade': g if is_graded else None,
                'is_graded': is_graded,
            }
        )

    _summaries, overall_avg, year_reports = student_semester_report(student, student_view=True)
    primary_report, semester_panels, semester_panel_map = _build_portal_semester_panels(
        student, enrollments, year_reports
    )
    active_school_year = primary_report['school_year'] if primary_report else ''
    annual_enrollments = list(
        AnnualEnrollment.objects.filter(student=student)
        .select_related('academic_class').order_by('-academic_class__school_year')
    )
    requested_enrollment = request.GET.get('annual_enrollment')
    annual_enrollment = next(
        (item for item in annual_enrollments if str(item.pk) == requested_enrollment), None
    )
    if annual_enrollment is None:
        annual_enrollment = next(
            (item for item in annual_enrollments if item.status == AnnualEnrollment.Status.ACTIVE),
            annual_enrollments[0] if annual_enrollments else None,
        )
    annual_results = OfficialStudentResult.objects.filter(
        enrollment=annual_enrollment,
        roster__result_type=OfficialResultRoster.ResultType.ANNUAL,
        roster__published=True,
    ).select_related('roster').order_by('-roster__generated_at').first() if annual_enrollment else None
    return render(
        request,
        'school/my_dashboard.html',
        {
            'student': student,
            'announcements': announcements,
            'enrollments': enrollments,
            'recent_grades': recent_grades,
            'recent_assignments': recent_assignments,
            'overall_avg': overall_avg,
            'year_reports': year_reports,
            'primary_report': primary_report,
            'semester_panels': semester_panels,
            'semester_panel_map': semester_panel_map,
            'active_school_year': active_school_year,
            'annual_enrollment': annual_enrollment,
            'annual_enrollments': annual_enrollments,
            'annual_results': annual_results,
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
def teacher_assessments(request):
    """Enter marks only for class subjects assigned to the signed-in teacher."""
    if request.user.is_student_user:
        return redirect('school:my_dashboard')
    offerings = ClassSubject.objects.select_related('academic_class', 'subject', 'teacher__user')
    if not request.user.is_school_admin:
        try:
            offerings = offerings.filter(teacher=request.user.teacher_profile)
        except Exception:
            offerings = offerings.none()
    selected_offering = offerings.filter(pk=request.GET.get('class_subject') or request.POST.get('class_subject')).first()
    terms = AcademicTerm.objects.none()
    selected_term = None
    if selected_offering:
        terms = AcademicTerm.objects.filter(school_year=selected_offering.academic_class.school_year).order_by('sort_order', 'starts_on')
        selected_term = terms.filter(pk=request.GET.get('term') or request.POST.get('term')).first()
    rules = []
    if selected_offering and selected_term:
        for sort_order, (name, maximum) in enumerate(STANDARD_COMPONENTS.items(), start=1):
            assessment_type, _ = AssessmentType.objects.get_or_create(name=name, defaults={'sort_order': sort_order})
            rule, _ = AssessmentRule.objects.get_or_create(
                class_subject=selected_offering,
                term=selected_term,
                assessment_type=assessment_type,
                defaults={'max_points': maximum},
            )
            if rule.max_points != maximum:
                rule.max_points = maximum
                rule.save(update_fields=['max_points'])
            rules.append(rule)
    enrollments = AnnualEnrollment.objects.filter(
        academic_class=selected_offering.academic_class,
        status=AnnualEnrollment.Status.ACTIVE,
    ).select_related('student').order_by('student__last_name', 'student__first_name') if selected_offering else AnnualEnrollment.objects.none()
    if request.method == 'POST' and selected_offering and selected_term:
        finalize_marks = request.user.is_school_admin and 'finalize_marks' in request.POST
        submit_marks = not request.user.is_school_admin and 'submit_marks' in request.POST
        for enrollment in enrollments:
            for rule in rules:
                field_name = f'mark_{enrollment.pk}_{rule.pk}'
                raw = request.POST.get(field_name, '').strip()
                mark, _ = AssessmentMark.objects.get_or_create(enrollment=enrollment, assessment_rule=rule)
                old_points = mark.points
                if mark.is_finalized and not request.user.is_school_admin:
                    if field_name not in request.POST:
                        continue
                    if raw != (str(mark.points) if mark.points is not None else ''):
                        messages.error(request, 'A finalized mark cannot be changed without administrator authorization.')
                        return redirect(f"{request.path}?class_subject={selected_offering.pk}&term={selected_term.pk}")
                mark.points = raw or None
                try:
                    mark.full_clean()
                    mark.save()
                except (ValidationError, ValueError):
                    messages.error(request, f'Invalid mark for {enrollment.student} · {rule.assessment_type}.')
                    return redirect(f"{request.path}?class_subject={selected_offering.pk}&term={selected_term.pk}")
                if request.user.is_school_admin and old_points != mark.points:
                    StudentSemesterReview.objects.filter(
                        enrollment=enrollment, class_subject=selected_offering, term=selected_term,
                    ).update(status=StudentSemesterReview.Status.PENDING, student_note='', reviewed_at=None)
        if finalize_marks or submit_marks:
            saved_marks = AssessmentMark.objects.filter(enrollment__in=enrollments, assessment_rule__in=rules)
            if saved_marks.count() != enrollments.count() * rules.count() or saved_marks.filter(points__isnull=True).exists():
                messages.error(request, 'Complete every student mark before submitting this class subject and semester.')
                return redirect(f"{request.path}?class_subject={selected_offering.pk}&term={selected_term.pk}")
            saved_marks.update(is_finalized=True)
            messages.success(request, 'Marks submitted. Students can now review and accept their course results.')
            return redirect(f"{request.path}?class_subject={selected_offering.pk}&term={selected_term.pk}")
        messages.success(request, 'Assessment marks saved.')
        return redirect(f"{request.path}?class_subject={selected_offering.pk}&term={selected_term.pk}")
    rules = list(rules)
    marks = {
        (mark.enrollment_id, mark.assessment_rule_id): mark.points
        for mark in AssessmentMark.objects.filter(enrollment__in=enrollments, assessment_rule__in=rules)
    }
    finalized_marks = {
        (mark.enrollment_id, mark.assessment_rule_id): mark.is_finalized
        for mark in AssessmentMark.objects.filter(enrollment__in=enrollments, assessment_rule__in=rules)
    }
    class_performance = []
    for rule in rules:
        values = [value for (enrollment_id, rule_id), value in marks.items() if rule_id == rule.pk and value is not None]
        class_performance.append({
            'rule': rule,
            'average': (sum(values, 0) / len(values)) if values else None,
            'marked_count': len(values),
            'student_count': len(enrollments),
        })
    mark_rows = [
        {'enrollment': enrollment, 'cells': [
            {'rule': rule, 'value': marks.get((enrollment.pk, rule.pk)), 'finalized': finalized_marks.get((enrollment.pk, rule.pk), False)} for rule in rules
        ]}
        for enrollment in enrollments
    ]
    return render(request, 'school/teacher_assessments.html', {
        'offerings': offerings, 'selected_offering': selected_offering,
        'terms': terms, 'selected_term': selected_term, 'rules': rules,
        'enrollments': enrollments, 'mark_rows': mark_rows,
        'class_performance': class_performance,
        'can_finalize_marks': request.user.is_school_admin,
        'can_submit_marks': not request.user.is_school_admin,
    })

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
