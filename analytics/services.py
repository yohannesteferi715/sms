"""Aggregate queries for the admin analytics dashboard."""

from datetime import date, timedelta

from school.academic import attendance_rate_for_sections, enrollment_course_summary, student_transcript
from school.models import ClassSection, DisciplineRecord, Enrollment, Student, Subject


def grade_gender_breakdown():
    """Rows per grade level with counts by gender (female, male only)."""
    level_labels = dict(Student.GradeLevel.choices)
    rows = []
    for level, _lbl in Student.GradeLevel.choices:
        base = Student.objects.filter(grade_level=level)
        rows.append(
            {
                'level': level,
                'label': level_labels.get(level, str(level)),
                'female': base.filter(gender=Student.Gender.FEMALE).count(),
                'male': base.filter(gender=Student.Gender.MALE).count(),
                'total': base.count(),
            }
        )
    totals = {
        'female': Student.objects.filter(gender=Student.Gender.FEMALE).count(),
        'male': Student.objects.filter(gender=Student.Gender.MALE).count(),
        'total': Student.objects.count(),
    }
    return rows, totals


def subject_pass_counts(threshold: float, term=None):
    """
    Per subject: distinct students enrolled, and distinct graded students with course average >= threshold.
    When ``term`` is set, only sections in that term's school year and assignments in that term count.
    """
    subjects = Subject.objects.all().order_by('code')
    result = []
    for subj in subjects:
        enrollments = Enrollment.objects.filter(section__subject=subj).select_related('student', 'section')
        if term is not None:
            enrollments = enrollments.filter(section__school_year=term.school_year)
        enrolled_ids = set()
        graded_ids = set()
        passing_ids = set()
        for en in enrollments:
            enrolled_ids.add(en.student_id)
            summary = enrollment_course_summary(en, term=term, student_view=False)
            cp = summary['course_pct']
            if cp is not None:
                graded_ids.add(en.student_id)
                if float(cp) >= threshold:
                    passing_ids.add(en.student_id)
        n_enrolled = len(enrolled_ids)
        n_graded = len(graded_ids)
        n_pass = len(passing_ids)
        pass_pct = round(100.0 * n_pass / n_graded, 1) if n_graded else None
        result.append(
            {
                'subject': subj,
                'enrolled': n_enrolled,
                'graded': n_graded,
                'passing': n_pass,
                'pass_pct': pass_pct,
            }
        )
    return result


def students_passing_all_subjects(subject_ids: list[int], threshold: float, term=None) -> tuple[int, int]:
    """
    Of students who have at least one graded enrollment in every selected subject,
    count how many have course average >= threshold in each (best section per subject).
    """
    if not subject_ids:
        return 0, 0

    subject_ids_set = set(int(x) for x in subject_ids)
    valid_subject_ids = set(Subject.objects.filter(pk__in=subject_ids_set).values_list('pk', flat=True))
    if not valid_subject_ids:
        return 0, 0

    eligible = []
    for student in Student.objects.all():
        best_pct_by_subject = {}
        en_qs = student.enrollments.select_related('section__subject')
        if term is not None:
            en_qs = en_qs.filter(section__school_year=term.school_year)
        for en in en_qs:
            sid = en.section.subject_id
            if sid not in valid_subject_ids:
                continue
            summary = enrollment_course_summary(en, term=term, student_view=False)
            cp = summary['course_pct']
            if cp is None:
                continue
            prev = best_pct_by_subject.get(sid)
            if prev is None or float(cp) > prev:
                best_pct_by_subject[sid] = float(cp)

        if len(best_pct_by_subject) < len(valid_subject_ids):
            continue
        eligible.append(best_pct_by_subject)

    passing = sum(
        1
        for pct_map in eligible
        if all(pct_map[sid] >= threshold for sid in valid_subject_ids)
    )
    return passing, len(eligible)


def section_performance_rows(threshold: float, term=None):
    """Per class section: roster size, graded count at/above threshold, pass %, mean course %."""
    rows = []
    sec_qs = ClassSection.objects.select_related('subject', 'teacher__user').order_by(
        'school_year', 'subject__code', 'name'
    )
    if term is not None:
        sec_qs = sec_qs.filter(school_year=term.school_year)
    for sec in sec_qs:
        enrollments = list(sec.enrollments.select_related('student'))
        if not enrollments:
            continue
        passing = 0
        pcts = []
        for en in enrollments:
            s = enrollment_course_summary(en, term=term, student_view=False)
            cp = s['course_pct']
            if cp is not None:
                fv = float(cp)
                pcts.append(fv)
                if fv >= threshold:
                    passing += 1
        n = len(enrollments)
        n_graded = len(pcts)
        mean_pct = round(sum(pcts) / n_graded, 1) if n_graded else None
        pass_pct = round(100.0 * passing / n_graded, 1) if n_graded else None
        rows.append(
            {
                'section': sec,
                'enrolled': n,
                'passing': passing,
                'pass_pct': pass_pct,
                'mean_pct': mean_pct,
                'graded_count': n_graded,
            }
        )
    return rows


def student_overall_averages(term=None):
    """List of (Student, overall_pct) for students with at least one graded course."""
    ranked = []
    for st in Student.objects.all():
        _summaries, overall = student_transcript(st, term=term, student_view=False)
        if overall is not None:
            ranked.append((st, float(overall)))
    ranked.sort(key=lambda x: x[1])
    return ranked


def at_risk_and_honor_lists(threshold: float, honor_threshold: float, term=None, limit=20, ranked=None):
    """
    Lowest overall averages below ``threshold``, and highest at/above ``max(honor_threshold, threshold)``.
    """
    if ranked is None:
        ranked = student_overall_averages(term=term)
    effective_honor = max(honor_threshold, threshold)
    at_risk = [(s, p) for s, p in ranked if p < threshold][:limit]
    honor = [(s, p) for s, p in reversed(ranked) if p >= effective_honor][:limit]
    return at_risk, honor


def overall_school_stats(term=None, ranked=None):
    """Mean overall % and count of students with a computable overall average."""
    if ranked is None:
        ranked = student_overall_averages(term=term)
    if not ranked:
        return None, 0
    pcts = [p for _s, p in ranked]
    return round(sum(pcts) / len(pcts), 1), len(pcts)


def grade_distribution_bins(term=None, ranked=None):
    """Histogram buckets for overall student averages."""
    if ranked is None:
        ranked = student_overall_averages(term=term)
    b = {'90': 0, '80': 0, '70': 0, '60': 0, 'low': 0}
    for _st, o in ranked:
        if o >= 90:
            b['90'] += 1
        elif o >= 80:
            b['80'] += 1
        elif o >= 70:
            b['70'] += 1
        elif o >= 60:
            b['60'] += 1
        else:
            b['low'] += 1
    pairs = [
        ('90–100%', b['90']),
        ('80–89.9%', b['80']),
        ('70–79.9%', b['70']),
        ('60–69.9%', b['60']),
        ('Below 60%', b['low']),
    ]
    max_c = max((c for _l, c in pairs), default=1) or 1
    return [{'label': label, 'count': c, 'max_count': max_c} for label, c in pairs]


def attendance_overview(since_days: int = 30):
    """School-wide attendance marks in all sections since ``since_days`` ago."""
    since = date.today() - timedelta(days=max(1, min(since_days, 365)))
    qs = ClassSection.objects.all()
    good, total = attendance_rate_for_sections(qs, since)
    pct = round(100.0 * good / total, 1) if total else None
    return {'since': since, 'good': good, 'total': total, 'pct': pct}


def open_incidents_by_grade():
    """Unresolved discipline records grouped by student grade level."""
    rows = []
    for level, lbl in Student.GradeLevel.choices:
        n = DisciplineRecord.objects.filter(resolved=False, student__grade_level=level).count()
        rows.append({'label': lbl, 'count': n})
    total = DisciplineRecord.objects.filter(resolved=False).count()
    return rows, total


def subject_mean_scores(term=None):
    """Average course % per subject (students counted once per subject, best section)."""
    subjects = Subject.objects.all().order_by('code')
    out = []
    for subj in subjects:
        best_by_student = {}
        en_qs = Enrollment.objects.filter(section__subject=subj).select_related('student', 'section')
        if term is not None:
            en_qs = en_qs.filter(section__school_year=term.school_year)
        for en in en_qs:
            sid = en.student_id
            s = enrollment_course_summary(en, term=term, student_view=False)
            cp = s['course_pct']
            if cp is None:
                continue
            fv = float(cp)
            if sid not in best_by_student or fv > best_by_student[sid]:
                best_by_student[sid] = fv
        if not best_by_student:
            out.append({'subject': subj, 'mean_pct': None, 'n': 0})
            continue
        vals = list(best_by_student.values())
        out.append(
            {
                'subject': subj,
                'mean_pct': round(sum(vals) / len(vals), 1),
                'n': len(vals),
            }
        )
    return out
