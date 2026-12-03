"""Grade summaries, transcript, and at-risk helpers."""

from datetime import date
from decimal import Decimal

from .models import Grade


def enrollment_course_summary(enrollment, term=None, student_view=False):
    """Graded line items for one enrollment, optional term filter.

    If ``student_view`` is True, unpublished assignments still appear as rows
    but scores are hidden and excluded from averages.
    """
    qs = Grade.objects.filter(enrollment=enrollment).select_related(
        'assignment', 'assignment__term', 'assignment__assessment_type'
    )
    if term is not None:
        qs = qs.filter(assignment__term=term)
    rows = []
    graded_count = 0
    total_earned = Decimal('0')
    total_max = Decimal('0')
    for g in qs.order_by('assignment__due_date', 'assignment__title'):
        if g.points is None:
            continue
        mp = g.assignment.max_points
        if not mp or mp <= 0:
            continue
        if student_view and not g.assignment.grades_published:
            rows.append(
                {
                    'grade': g,
                    'assignment': g.assignment,
                    'pct': None,
                    'pending': True,
                }
            )
            continue
        graded_count += 1
        total_earned += g.points
        total_max += mp
        pct = float(g.points / mp * 100)
        rows.append(
            {
                'grade': g,
                'assignment': g.assignment,
                'pct': pct,
                'pending': False,
            }
        )
    course_pct = float(total_earned / total_max * 100) if total_max > 0 else None
    return {
        'enrollment': enrollment,
        'rows': rows,
        'course_pct': course_pct,
        'graded_count': graded_count,
    }


def student_transcript(student, term=None, student_view=False):
    summaries = []
    for en in (
        student.enrollments.select_related('section', 'section__subject', 'section__teacher__user')
        .order_by('section__subject__code', 'section__name')
    ):
        summaries.append(enrollment_course_summary(en, term=term, student_view=student_view))
    pcts = [s['course_pct'] for s in summaries if s['course_pct'] is not None]
    overall = sum(pcts) / len(pcts) if pcts else None
    return summaries, overall


def section_at_risk_enrollments(section, threshold=70.0, term=None):
    out = []
    for en in section.enrollments.select_related('student'):
        summary = enrollment_course_summary(en, term=term)
        cp = summary['course_pct']
        if cp is not None and cp < threshold:
            out.append({'enrollment': en, 'pct': cp, 'summary': summary})
    return sorted(out, key=lambda x: x['pct'])


def attendance_rate_for_sections(section_queryset, since_date):
    """
    Return (present_or_excused_count, total_marked) for attendance records
    in the given sections since since_date.
    """
    from .models import AttendanceRecord

    recs = AttendanceRecord.objects.filter(
        enrollment__section__in=section_queryset,
        date__gte=since_date,
        date__lte=date.today(),
    )
    total = recs.count()
    if not total:
        return 0, 0
    good = recs.exclude(status=AttendanceRecord.Status.ABSENT).count()
    return good, total
