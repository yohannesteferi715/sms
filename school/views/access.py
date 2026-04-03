"""Shared query helpers and section context (low coupling to HTTP views)."""

from datetime import date, timedelta

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Q
from django.http import Http404

from ..forms import EnrollmentForm
from ..models import ClassSection, SchoolCalendarEvent, TeacherProfile


def ensure_staff_not_student(request):
    if request.user.is_authenticated and request.user.is_student_user:
        raise Http404()


def get_portal_student(user):
    if not user.is_authenticated or not user.is_student_user:
        return None
    try:
        return user.student_profile
    except ObjectDoesNotExist:
        return None


def sections_for_user(user):
    qs = ClassSection.objects.select_related('subject', 'teacher__user')
    if user.is_school_admin:
        return qs
    try:
        profile = user.teacher_profile
    except TeacherProfile.DoesNotExist:
        return qs.none()
    return qs.filter(teacher=profile)


def calendar_events_for_user(user, *, horizon_days=90, lookback_days=7):
    today = date.today()
    start = today - timedelta(days=lookback_days)
    end = today + timedelta(days=horizon_days)
    qs = SchoolCalendarEvent.objects.filter(event_date__gte=start, event_date__lte=end)
    if user.is_student_user:
        return qs.filter(
            Q(audience=SchoolCalendarEvent.Audience.EVERYONE)
            | Q(audience=SchoolCalendarEvent.Audience.STUDENTS)
        )
    return qs.filter(
        Q(audience=SchoolCalendarEvent.Audience.EVERYONE)
        | Q(audience=SchoolCalendarEvent.Audience.STAFF)
    )


def ordered_sections_for_schedule(section_qs):
    sections = list(section_qs.select_related('subject', 'teacher__user'))
    sections.sort(
        key=lambda s: (
            s.period is None,
            s.period if s.period is not None else 999,
            s.subject.code,
            s.name,
        )
    )
    return sections


def section_detail_context(section, enrollment_form=None):
    if enrollment_form is None:
        enrollment_form = EnrollmentForm(section=section)
    return {
        'section': section,
        'enrollments': section.enrollments.select_related('student'),
        'assignments': section.assignments.select_related('term', 'assessment_type').all()[:20],
        'enrollment_form': enrollment_form,
    }
