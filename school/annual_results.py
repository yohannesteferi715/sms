"""Calculations for the annual class and two-semester assessment structure."""

from datetime import date
from decimal import Decimal

from .models import AcademicTerm, AssessmentMark, PromotionRule


STANDARD_COMPONENTS = {'Exercise': Decimal('20.00'), 'Midterm': Decimal('30.00'), 'Final Exam': Decimal('50.00')}


def annual_result(enrollment, finalized_only=False):
    """Return per-subject semester totals, annual averages, and promotion decision."""
    class_subjects = list(enrollment.academic_class.class_subjects.select_related('subject'))
    semesters = list(AcademicTerm.objects.filter(
        school_year=enrollment.academic_class.school_year
    ).order_by('sort_order', 'starts_on')[:2])
    if len(semesters) != 2:
        semesters = []
    rows = []
    for offering in class_subjects:
        semester_totals = []
        semester_details = []
        for semester in semesters:
            mark_query = AssessmentMark.objects.filter(
                enrollment=enrollment,
                assessment_rule__class_subject=offering,
                assessment_rule__term=semester,
            )
            if finalized_only:
                mark_query = mark_query.filter(is_finalized=True)
            marks = list(mark_query.select_related('assessment_rule'))
            rules = list(
                offering.assessment_rules.filter(term=semester, assessment_type__name__in=STANDARD_COMPONENTS)
                .select_related('assessment_type')
            )
            rules.sort(key=lambda rule: list(STANDARD_COMPONENTS).index(rule.assessment_type.name))
            mark_by_rule = {mark.assessment_rule_id: mark for mark in marks}
            if len(rules) != len(STANDARD_COMPONENTS) or any(
                rule.max_points != STANDARD_COMPONENTS[rule.assessment_type.name]
                or mark_by_rule.get(rule.pk) is None
                or mark_by_rule[rule.pk].points is None
                for rule in rules
            ):
                total = None
            else:
                total = sum((mark_by_rule[rule.pk].points for rule in rules), Decimal('0'))
            semester_totals.append(total)
            semester_details.append([
                {'assessment_type': rule.assessment_type, 'points': mark_by_rule[rule.pk].points if mark_by_rule.get(rule.pk) else None, 'max_points': rule.max_points, 'finalized': bool(mark_by_rule.get(rule.pk) and mark_by_rule[rule.pk].is_finalized)}
                for rule in rules
            ])
        subject_avg = (semester_totals[0] + semester_totals[1]) / 2 if len(semester_totals) == 2 and all(
            value is not None for value in semester_totals
        ) else None
        rows.append({
            'class_subject': offering,
            'semester_totals': semester_totals,
            'semesters': [
                {'term': semesters[index], 'total': semester_totals[index], 'assessments': semester_details[index]}
                for index in range(len(semesters))
            ],
            'semester_details': semester_details,
            'annual_average': subject_avg,
        })

    valid_subjects = [row['annual_average'] for row in rows if row['annual_average'] is not None]
    overall = sum(valid_subjects, Decimal('0')) / len(class_subjects) if class_subjects and len(valid_subjects) == len(class_subjects) else None
    rule = PromotionRule.objects.filter(school_year=enrollment.academic_class.school_year).first()
    status = None
    year_complete = len(semesters) == 2 and date.today() >= semesters[1].ends_on
    if overall is not None and rule and year_complete:
        failed = sum(
            1 for row in rows
            if row['annual_average'] is not None
            and rule.minimum_subject_average is not None
            and row['annual_average'] < rule.minimum_subject_average
        )
        status = 'PASSED' if overall >= rule.minimum_annual_average and failed <= rule.maximum_failed_subjects else 'FAILED'
    return {'rows': rows, 'overall_average': overall, 'status': status, 'promotion_rule': rule}
