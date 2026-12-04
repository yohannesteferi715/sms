"""Staff home dashboard and schedule."""

from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.utils import timezone

from ..academic import attendance_rate_for_sections
from ..attendance_summary import students_with_frequent_absences
from ..models import (
    AcademicTerm,
    Announcement,
    DisciplineRecord,
    GradeFeedbackNotification,
    Student,
    TeacherProfile,
)
from .access import calendar_events_for_user, ordered_sections_for_schedule, sections_for_user


@login_required
def dashboard(request):
    user = request.user
    if user.is_student_user:
        return redirect('school:my_dashboard')
    section_qs = sections_for_user(user)
    now = timezone.now()
    ann_qs = Announcement.objects.filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
    if user.is_school_admin:
        pass
    else:
        ann_qs = ann_qs.filter(visibility=Announcement.Visibility.ALL_STAFF)
    announcements = ann_qs.select_related('author')[:6]

    since = date.today() - timedelta(days=7)
    att_good, att_total = attendance_rate_for_sections(section_qs, since)
    att_pct = round(100 * att_good / att_total, 1) if att_total else None

    ctx = {
        'section_count': section_qs.count(),
        'student_count': None,
        'teacher_count': None,
        'recent_sections': section_qs.order_by('-school_year', 'subject__code', 'name')[:8],
        'announcements': announcements,
        'attendance_week_good': att_good,
        'attendance_week_total': att_total,
        'attendance_week_pct': att_pct,
        'attendance_week_since': since,
    }
    if user.is_school_admin:
        ctx['student_count'] = Student.objects.count()
        ctx['teacher_count'] = TeacherProfile.objects.count()
        ctx['open_incidents'] = DisciplineRecord.objects.filter(resolved=False).count()
        ctx['current_terms'] = AcademicTerm.objects.filter(is_current=True).order_by('school_year', 'sort_order')
        level_labels = dict(Student.GradeLevel.choices)
        grade_rows = []
        max_n = 1
        for row in (
            Student.objects.values('grade_level').annotate(n=Count('id')).order_by('grade_level')
        ):
            max_n = max(max_n, row['n'])
            grade_rows.append(
                {
                    'label': level_labels.get(row['grade_level'], str(row['grade_level'])),
                    'n': row['n'],
                    'level': row['grade_level'],
                }
            )
        ctx['students_by_grade'] = grade_rows
        ctx['grade_chart_max'] = max_n
        ctx['chronic_absence_rows'] = students_with_frequent_absences(
            since_days=30,
            min_absences=4,
            limit=15,
        )
    ctx['calendar_events'] = calendar_events_for_user(user).order_by('event_date', 'title')[:12]
    ctx['grade_feedback_notifications'] = (
        GradeFeedbackNotification.objects.filter(recipient=user, read=False)
        .select_related('grade__assignment', 'grade__enrollment__student')
        .order_by('-created_at')[:20]
    )
    return render(request, 'school/dashboard.html', ctx)


@login_required
def staff_schedule(request):
    if request.user.is_student_user:
        return redirect('school:my_schedule')
    if request.user.is_school_admin:
        return redirect('school:admin_timetable')
    sections = ordered_sections_for_schedule(sections_for_user(request.user))
    return render(request, 'school/staff_schedule.html', {'sections': sections})
