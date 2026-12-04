"""Administrator-controlled official result generation and transcript views."""

from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Max, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from ..annual_results import annual_result
from ..models import (
    AcademicClass, AcademicTerm, AnnualEnrollment, OfficialResultRoster,
    OfficialStudentResult, PromotionRule, Student,
    StudentSemesterReview,
)
from .learning_tasks import _formal_transcript_pdf, _result_pdf


OFFICIAL_NOTICE = (
    'This document is generated electronically by the school management system. '
    'It is not considered an officially certified document until it has been '
    'physically signed and verified by the authorized school office.'
)


def _admin_only(request):
    if not request.user.is_school_admin:
        raise Http404()


def _as_decimal(value):
    return str(value) if value is not None else None


def _make_roster_rows(academic_class, result_type, term):
    enrollments = AnnualEnrollment.objects.filter(
        academic_class=academic_class,
    ).select_related('student').order_by('student__last_name', 'student__first_name')
    roster_rows, missing = [], []
    rule = PromotionRule.objects.filter(school_year=academic_class.school_year).first()
    if rule is None:
        missing.append('Configure promotion rules for this academic year before generating official results')

    for enrollment in enrollments:
        calculated = annual_result(enrollment, finalized_only=True)
        subjects = []
        totals_for_average = []
        for row in calculated['rows']:
            review_terms = [term] if result_type == OfficialResultRoster.ResultType.SEMESTER else list(
                AcademicTerm.objects.filter(school_year=academic_class.school_year).order_by('sort_order')
            )
            for review_term in review_terms:
                review = StudentSemesterReview.objects.filter(
                    enrollment=enrollment, class_subject=row['class_subject'], term=review_term,
                ).first()
                if review is None or review.status != StudentSemesterReview.Status.ACCEPTED:
                    state = review.get_status_display().lower() if review else 'awaiting student review'
                    missing.append(f'{enrollment.student.student_id} · {row["class_subject"].subject.name}: {review_term.name} {state}')
            if result_type == OfficialResultRoster.ResultType.SEMESTER:
                detail = next((item for item in row['semesters'] if item['term'].pk == term.pk), None)
                if detail is None or detail['total'] is None:
                    missing.append(f'{enrollment.student.student_id} · {row["class_subject"].subject.name}: incomplete {term.name} marks')
                    continue
                totals_for_average.append(detail['total'])
                subjects.append({
                    'subject': row['class_subject'].subject.name,
                    'total': _as_decimal(detail['total']),
                    'assessments': [
                        {'type': item['assessment_type'].name, 'points': _as_decimal(item['points']), 'max_points': _as_decimal(item['max_points'])}
                        for item in detail['assessments']
                    ],
                })
            else:
                if row['annual_average'] is None:
                    missing.append(f'{enrollment.student.student_id} · {row["class_subject"].subject.name}: incomplete finalized semester marks')
                subjects.append({
                    'subject': row['class_subject'].subject.name,
                    'annual_average': _as_decimal(row['annual_average']),
                    'semesters': [
                        {
                            'term': item['term'].name,
                            'total': _as_decimal(item['total']),
                            'assessments': [
                                {'type': mark['assessment_type'].name, 'points': _as_decimal(mark['points']), 'max_points': _as_decimal(mark['max_points'])}
                                for mark in item['assessments']
                            ],
                        }
                        for item in row['semesters']
                    ],
                })

        if not calculated['rows']:
            missing.append(f'{enrollment.student.student_id}: no class subjects are configured')
        if result_type == OfficialResultRoster.ResultType.SEMESTER:
            average = sum(totals_for_average, Decimal('0')) / len(calculated['rows']) if calculated['rows'] and len(totals_for_average) == len(calculated['rows']) else None
            threshold = rule.minimum_annual_average if rule else None
            status = ('PASSED' if average >= threshold else 'FAILED') if average is not None and threshold is not None else ''
        else:
            average = calculated['overall_average']
            status = calculated['status'] or ''
            if status == '':
                missing.append(f'{enrollment.student.student_id}: annual promotion decision is not available yet')
        roster_rows.append({
            'enrollment': enrollment,
            'subjects': subjects,
            'overall_average': average,
            'status': status,
        })
    return roster_rows, missing


@login_required
def result_management(request):
    _admin_only(request)
    classes = AcademicClass.objects.order_by('-school_year', 'grade_level', 'section_code')
    class_id = request.POST.get('academic_class') if request.method == 'POST' else request.GET.get('academic_class', '')
    academic_class = classes.filter(pk=class_id).first() if class_id else None
    terms = AcademicTerm.objects.filter(school_year=academic_class.school_year).order_by('sort_order', 'starts_on') if academic_class else AcademicTerm.objects.none()
    result_type = request.POST.get('result_type') if request.method == 'POST' else request.GET.get('result_type', OfficialResultRoster.ResultType.ANNUAL)
    term_id = request.POST.get('term') if request.method == 'POST' else request.GET.get('term', '')
    term = terms.filter(pk=term_id).first() if term_id else None
    preview_rows, missing = [], []

    if academic_class and result_type in (OfficialResultRoster.ResultType.ANNUAL, OfficialResultRoster.ResultType.SEMESTER):
        if result_type == OfficialResultRoster.ResultType.ANNUAL or term:
            preview_rows, missing = _make_roster_rows(academic_class, result_type, term)

    if request.method == 'POST' and request.POST.get('action') == 'generate':
        if not academic_class:
            messages.error(request, 'Choose a class before generating results.')
        elif result_type == OfficialResultRoster.ResultType.SEMESTER and not term:
            messages.error(request, 'Choose a semester before generating results.')
        elif missing:
            messages.error(request, f'Results were not generated. Resolve {len(missing)} incomplete or unfinalized result item(s) first.')
        elif not preview_rows:
            messages.error(request, 'There are no active students to include in this roster.')
        else:
            with transaction.atomic():
                AcademicClass.objects.select_for_update().get(pk=academic_class.pk)
                version = (OfficialResultRoster.objects.filter(
                    academic_class=academic_class,
                    result_type=result_type,
                    term=term,
                ).aggregate(value=Max('version'))['value'] or 0) + 1
                result_roster = OfficialResultRoster.objects.create(
                    academic_class=academic_class,
                    result_type=result_type,
                    term=term if result_type == OfficialResultRoster.ResultType.SEMESTER else None,
                    version=version,
                    generated_by=request.user,
                )
                OfficialStudentResult.objects.bulk_create([
                    OfficialStudentResult(
                        roster=result_roster,
                        enrollment=row['enrollment'],
                        overall_average=row['overall_average'],
                        status=row['status'],
                        subject_results=row['subjects'],
                    ) for row in preview_rows
                ])
            messages.success(request, f'Official result roster version {version} was generated and published.')
            return redirect('school:official_result_roster', roster_pk=result_roster.pk)

    selected_rosters = OfficialResultRoster.objects.filter(academic_class=academic_class) if academic_class else OfficialResultRoster.objects.none()
    return render(request, 'school/result_management.html', {
        'classes': classes,
        'academic_class': academic_class,
        'terms': terms,
        'term': term,
        'result_type': result_type,
        'preview_rows': preview_rows,
        'missing': missing,
        'rosters': selected_rosters.select_related('generated_by', 'term'),
    })


@login_required
def official_result_roster(request, roster_pk):
    _admin_only(request)
    roster = get_object_or_404(
        OfficialResultRoster.objects.select_related('academic_class', 'term', 'generated_by'),
        pk=roster_pk,
    )
    rows = roster.student_results.select_related('enrollment__student').all()
    return render(request, 'school/official_result_roster.html', {'roster': roster, 'rows': rows})


def _roster_pdf_lines(roster, rows):
    result_label = roster.term.name if roster.term_id else 'Annual Result'
    lines = [
        'RH  |  RIVERSIDE HIGH SCHOOL', 'OFFICIAL CLASS RESULT ROSTER',
        f'Academic year: {roster.academic_class.school_year}',
        f'Grade {roster.academic_class.grade_level} · Section {roster.academic_class.section_code}',
        f'Result: {result_label} · Version {roster.version}',
        f'Generated: {roster.generated_at:%Y-%m-%d}', '',
    ]
    for record in rows:
        student = record.enrollment.student
        lines.append(f'{student.student_id} | {student.full_name} | Average: {record.overall_average if record.overall_average is not None else "Pending"} | {record.status or "Pending"}')
        for subject in record.subject_results:
            value = subject.get('annual_average', subject.get('total'))
            lines.append(f'  {subject["subject"]}: {value if value is not None else "Pending"}')
            for semester in subject.get('semesters', []):
                lines.append(f'    {semester["term"]}: {semester["total"] if semester["total"] is not None else "Pending"}')
                for mark in semester.get('assessments', []):
                    lines.append(f'      {mark["type"]}: {mark["points"] if mark["points"] is not None else "Pending"} / {mark["max_points"]}')
            for mark in subject.get('assessments', []):
                lines.append(f'    {mark["type"]}: {mark["points"] if mark["points"] is not None else "Pending"} / {mark["max_points"]}')
    lines += ['', 'OFFICIAL NOTICE', OFFICIAL_NOTICE, '',
              'Prepared by: ______________________________',
              'Checked by: _______________________________',
              'Authorized School Office Signature: _______________________________',
              'Official School Stamp: _______________________________',
              'Date: ______________________________']
    return lines


@login_required
def official_result_pdf(request, roster_pk):
    _admin_only(request)
    roster = get_object_or_404(OfficialResultRoster.objects.select_related('academic_class', 'term'), pk=roster_pk)
    rows = list(roster.student_results.select_related('enrollment__student'))
    response = HttpResponse(_result_pdf(_roster_pdf_lines(roster, rows), school_mark=True), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="class-results-{roster.academic_class.grade_level}-{roster.academic_class.section_code}-v{roster.version}.pdf"'
    return response


@login_required
def transcript_search(request):
    _admin_only(request)
    query = request.GET.get('q', '').strip()
    students = Student.objects.none()
    student = None
    if query:
        student_matches = Student.objects.filter(
            Q(student_id__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query)
        ).order_by('last_name', 'first_name')
        student_id = request.GET.get('student')
        student = student_matches.filter(pk=student_id).first() if student_id else (student_matches.first() if student_matches.count() == 1 else None)
        students = student_matches[:30]
    transcript_query = OfficialStudentResult.objects.filter(
        enrollment__student=student,
        roster__result_type=OfficialResultRoster.ResultType.ANNUAL,
        roster__published=True,
    ).select_related('roster__academic_class', 'enrollment').order_by('-roster__generated_at') if student else OfficialStudentResult.objects.none()
    records_by_class = {}
    for record in transcript_query:
        records_by_class.setdefault(record.roster.academic_class_id, record)
    records = sorted(records_by_class.values(), key=lambda record: record.roster.academic_class.school_year)
    return render(request, 'school/transcript_search.html', {
        'query': query, 'students': students, 'student': student, 'records': records,
    })


@login_required
def official_student_transcript_pdf(request, student_pk):
    _admin_only(request)
    student = get_object_or_404(Student, pk=student_pk)
    transcript_query = OfficialStudentResult.objects.filter(
        enrollment__student=student,
        roster__result_type=OfficialResultRoster.ResultType.ANNUAL,
        roster__published=True,
    ).select_related('roster__academic_class').order_by('-roster__generated_at')
    records_by_class = {}
    for record in transcript_query:
        records_by_class.setdefault(record.roster.academic_class_id, record)
    records = sorted(records_by_class.values(), key=lambda record: record.roster.academic_class.school_year)
    transcript_records = []
    for record in records:
        academic_class = record.roster.academic_class
        subjects = []
        for subject in record.subject_results:
            semesters = []
            for semester in subject.get('semesters', []):
                semesters.append({
                    'term': semester.get('term'),
                    'total': semester.get('total'),
                    'assessments': semester.get('assessments', []),
                })
            subjects.append({
                'subject': subject.get('subject', ''),
                'semesters': semesters,
                'annual_average': subject.get('annual_average'),
            })
        average = record.overall_average
        transcript_records.append({
            'academic_class': academic_class,
            'enrollment_status': record.enrollment.get_status_display(),
            'status': record.status or 'Pending',
            'average': f'{average:.1f}%' if average is not None else 'Pending',
            'subjects': subjects,
        })
    pdf_bytes = _formal_transcript_pdf(
        student.full_name,
        student.student_id,
        transcript_records,
        generated_on=date.today().isoformat(),
    )
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="transcript-{student.student_id}.pdf"'
    return response


@login_required
def student_official_results(request):
    """Students can only see their own published snapshots, with no export action."""
    from .access import require_portal_student

    student, response = require_portal_student(request)
    if response is not None:
        return response
    enrollments = AnnualEnrollment.objects.filter(student=student).select_related('academic_class').order_by('-academic_class__school_year')
    enrollment_id = request.GET.get('enrollment')
    selected = enrollments.filter(pk=enrollment_id).first() if enrollment_id else enrollments.first()
    result_query = OfficialStudentResult.objects.filter(
        enrollment=selected,
        roster__published=True,
    ).select_related('roster__term', 'roster__academic_class').order_by('-roster__generated_at') if selected else OfficialStudentResult.objects.none()
    latest_results, seen = [], set()
    for result in result_query:
        key = (result.roster.result_type, result.roster.term_id)
        if key not in seen:
            latest_results.append(result)
            seen.add(key)
    return render(request, 'school/student_annual_results.html', {
        'student': student, 'enrollments': enrollments, 'selected_enrollment': selected,
        'official_results': latest_results,
    })
