"""Grade summaries, transcript, and at-risk helpers."""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from .models import AcademicTerm, Assignment, Grade


def letter_grade(pct):
    """Map numeric percentage [0..100] to a concise letter grade."""
    if pct is None:
        return '—'
    for cutoff, label in (
        (90, 'A'),
        (85, 'A-'),
        (80, 'B+'),
        (75, 'B'),
        (70, 'B-'),
        (65, 'C+'),
        (60, 'C'),
        (50, 'D'),
    ):
        if pct >= cutoff:
            return label
    return 'F'


def enrollment_course_summary(enrollment, term=None, student_view=False):
    """Graded line items for one enrollment, optional term filter.

    When ``term`` is None and assignments span multiple semesters/terms,
    ``course_pct`` averages each graded term equally (e.g. 1st & 2nd Semester).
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
    earned_by_term = defaultdict(lambda: Decimal('0'))
    max_by_term = defaultdict(lambda: Decimal('0'))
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
        tid = g.assignment.term_id
        earned_by_term[tid] += g.points
        max_by_term[tid] += mp
        pct = float(g.points / mp * 100)
        rows.append(
            {
                'grade': g,
                'assignment': g.assignment,
                'pct': pct,
                'pending': False,
            }
        )
    term_pcts = {
        tid: float(earned_by_term[tid] / max_by_term[tid] * 100)
        for tid in earned_by_term
        if max_by_term[tid] > 0
    }
    if term is not None:
        course_pct = float(total_earned / total_max * 100) if total_max > 0 else None
    elif term_pcts:
        course_pct = sum(term_pcts.values()) / len(term_pcts)
    else:
        course_pct = None
    return {
        'enrollment': enrollment,
        'rows': rows,
        'course_pct': course_pct,
        'term_pcts': term_pcts,
        'graded_count': graded_count,
    }


def student_transcript(student, term=None, student_view=False, school_year=None):
    """Return (course_summaries, overall_course_avg) with equal weight per course."""
    en_qs = student.enrollments.select_related(
        'section', 'section__subject', 'section__teacher__user'
    ).order_by('section__subject__code', 'section__name')
    if term is not None:
        en_qs = en_qs.filter(section__school_year=term.school_year)
    elif school_year is not None:
        en_qs = en_qs.filter(section__school_year=school_year)
    summaries = [
        enrollment_course_summary(en, term=term, student_view=student_view)
        for en in en_qs
    ]
    pcts = [s['course_pct'] for s in summaries if s['course_pct'] is not None]
    overall = sum(pcts) / len(pcts) if pcts else None
    return summaries, overall


def student_semester_report(student, term=None, student_view=False):
    """Return (summaries, overall_avg, year_reports) with 1st/2nd semester & course averages."""
    summaries, overall_avg = student_transcript(student, term=term, student_view=student_view)
    if not summaries:
        return summaries, overall_avg, []

    by_year = {}
    for s in summaries:
        by_year.setdefault(s['enrollment'].section.school_year, []).append(s)

    year_order = sorted(by_year.keys(), reverse=True)
    terms_by_year = {}
    for t in AcademicTerm.objects.filter(school_year__in=year_order).order_by(
        'sort_order', 'starts_on', 'name'
    ):
        terms_by_year.setdefault(t.school_year, []).append(t)

    year_reports = []
    for yr in year_order:
        year_summaries = by_year[yr]
        year_terms = [term] if term is not None else terms_by_year.get(yr, [])
        course_rows = [
            {
                'enrollment': s['enrollment'],
                'term_cells': [s['term_pcts'].get(t.pk) for t in year_terms],
                'term_pcts': s['term_pcts'],
                'course_pct': s['course_pct'],
                'letter': letter_grade(s['course_pct']),
                'graded_count': s['graded_count'],
            }
            for s in year_summaries
        ]
        term_averages = []
        for idx in range(len(year_terms)):
            vals = [row['term_cells'][idx] for row in course_rows if row['term_cells'][idx] is not None]
            term_averages.append(sum(vals) / len(vals) if vals else None)
        course_pcts = [row['course_pct'] for row in course_rows if row['course_pct'] is not None]
        year_overall = sum(course_pcts) / len(course_pcts) if course_pcts else None
        year_reports.append(
            {
                'school_year': yr,
                'terms': year_terms,
                'course_rows': course_rows,
                'term_averages': term_averages,
                'year_overall': year_overall,
            }
        )
    return summaries, overall_avg, year_reports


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
