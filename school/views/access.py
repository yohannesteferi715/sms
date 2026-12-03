"""Shared query helpers and section context (low coupling to HTTP views)."""

from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth import logout
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from ..academic import section_at_risk_enrollments
from ..forms import EnrollmentForm
from ..models import AcademicTerm, ClassSection, SchoolCalendarEvent, TeacherProfile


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


def require_portal_student(request):
    """Return (student, None) for linked students, or (None, redirect_response)."""
    student = get_portal_student(request.user)
    if student is not None:
        return student, None
    if request.user.is_student_user:
        logout(request)
        messages.error(
            request,
            'This account is not linked to a student record. Contact the school office.',
        )
        return None, redirect('school:login')
    return None, redirect('school:dashboard')


def resolve_academic_term(raw_pk, *, school_year=None):
    """Safely resolve a term PK string without raising ValueError on non-integer input."""
    if not raw_pk:
        return None
    try:
        term_id = int(raw_pk)
    except (TypeError, ValueError):
        return None
    qs = AcademicTerm.objects.filter(pk=term_id)
    if school_year is not None:
        qs = qs.filter(school_year=school_year)
    return qs.first()


def safe_next_url(request, raw_next):
    """Return raw_next if it is a safe same-origin URL, else empty string."""
    if not raw_next:
        return ''
    if url_has_allowed_host_and_scheme(
        raw_next,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return raw_next
    return ''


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


def section_detail_context(section, enrollment_form=None, raw_term=None):
    if enrollment_form is None:
        enrollment_form = EnrollmentForm(section=section)
    term = resolve_academic_term(raw_term, school_year=section.school_year)
    return {
        'section': section,
        'enrollments': section.enrollments.select_related('student'),
        'assignments': section.assignments.select_related('term', 'assessment_type').all()[:20],
        'enrollment_form': enrollment_form,
        'at_risk': section_at_risk_enrollments(section, term=term),
        'grade_term_filter': term,
        'terms_for_year': AcademicTerm.objects.filter(school_year=section.school_year).order_by(
            'sort_order', 'starts_on'
        ),
    }
