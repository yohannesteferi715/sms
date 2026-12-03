import json
from datetime import date
from collections import Counter, defaultdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from ..models import (
    AcademicTerm, AnnualAttendanceRecord, AnnualEnrollment, AttendanceCorrection,
    AttendanceAlert, AttendancePolicy, AttendanceSession, ClassSubject,
)
from .access import require_portal_student
from .learning_tasks import _teacher_offerings


@login_required
def teacher_annual_attendance(request):
    if request.user.is_student_user:
        raise Http404()
    offerings = _teacher_offerings(request.user)
    offering = offerings.filter(pk=request.GET.get('class_subject') or request.POST.get('class_subject')).first()
    term = None
    session_date = request.GET.get('date') or request.POST.get('date') or date.today().isoformat()
    try:
        session_date = date.fromisoformat(session_date)
    except ValueError:
        session_date = date.today()
    period = request.GET.get('period') or request.POST.get('period') or '1'
    try:
        period = int(period)
    except (TypeError, ValueError):
        period = 1
    if not 1 <= period <= 12:
        period = 1
    terms = AcademicTerm.objects.filter(school_year=offering.academic_class.school_year).order_by('sort_order') if offering else AcademicTerm.objects.none()
    term = terms.filter(pk=request.GET.get('term') or request.POST.get('term')).first()
    enrollments = AnnualEnrollment.objects.filter(academic_class=offering.academic_class, status=AnnualEnrollment.Status.ACTIVE).select_related('student') if offering else AnnualEnrollment.objects.none()
    session = None
    rows = []
    if offering and term:
        session = AttendanceSession.objects.filter(class_subject=offering, term=term, session_date=session_date, period=period).first()
        existing = {r.enrollment_id: r for r in session.records.all()} if session else {}
        for enrollment in enrollments:
            record = existing.get(enrollment.pk)
            rows.append({'enrollment': enrollment, 'record': record})
    if request.method == 'POST' and offering and term:
        if session_date > date.today():
            messages.error(request, 'Attendance cannot be recorded for a future date.')
        else:
            with transaction.atomic():
                session, _ = AttendanceSession.objects.get_or_create(
                    class_subject=offering, term=term, session_date=session_date, period=period,
                    defaults={'recorded_by': request.user},
                )
                session.full_clean()
                for enrollment in enrollments:
                    rec, created = AnnualAttendanceRecord.objects.get_or_create(
                        session=session, enrollment=enrollment,
                        defaults={'recorded_by': request.user},
                    )
                    old = (rec.status, rec.reason, rec.custom_reason, rec.notes)
                    status = request.POST.get(f'status_{enrollment.pk}', AnnualAttendanceRecord.Status.PRESENT)
                    if status not in dict(AnnualAttendanceRecord.Status.choices):
                        status = AnnualAttendanceRecord.Status.PRESENT
                    rec.status = status
                    rec.reason = request.POST.get(f'reason_{enrollment.pk}', '') if status in {'A', 'E'} else ''
                    rec.custom_reason = request.POST.get(f'custom_{enrollment.pk}', '').strip()[:200] if status in {'A', 'E'} else ''
                    rec.notes = request.POST.get(f'note_{enrollment.pk}', '').strip()[:500]
                    rec.recorded_by = request.user
                    if not created and old != (rec.status, rec.reason, rec.custom_reason, rec.notes):
                        AttendanceCorrection.objects.create(
                            attendance=rec, old_status=old[0], old_reason=old[1],
                            old_custom_reason=old[2], old_notes=old[3], corrected_by=request.user,
                        )
                        AttendanceAlert.objects.create(attendance=rec, student=enrollment.student, kind=AttendanceAlert.Kind.CORRECTED)
                    rec.full_clean()
                    rec.save()
                    if created and status in {'A', 'L'}:
                        AttendanceAlert.objects.create(
                            attendance=rec, student=enrollment.student,
                            kind=AttendanceAlert.Kind.ABSENT if status == 'A' else AttendanceAlert.Kind.LATE,
                        )
                session.finalized = True
                session.save(update_fields=['finalized'])
            messages.success(request, 'Class-session attendance saved.')
            return redirect(f"{request.path}?class_subject={offering.pk}&term={term.pk}&date={session_date}&period={period}")
    return render(request, 'school/annual_attendance_take.html', {
        'offerings': offerings, 'offering': offering, 'terms': terms, 'term': term,
        'session_date': session_date, 'period': period, 'rows': rows,
        'statuses': AnnualAttendanceRecord.Status.choices,
        'reasons': AnnualAttendanceRecord.Reason.choices,
    })


@login_required
def student_annual_attendance(request):
    student, response = require_portal_student(request)
    if response is not None:
        return response
    qs = AnnualAttendanceRecord.objects.filter(enrollment__student=student).select_related(
        'session__class_subject__subject', 'session__class_subject__teacher__user',
        'session__class_subject__academic_class', 'session__term', 'enrollment__academic_class',
    )
    years = list(qs.values_list('session__term__school_year', flat=True).distinct().order_by('-session__term__school_year'))
    year = request.GET.get('year')
    semester = request.GET.get('term')
    subject = request.GET.get('subject')
    teacher = request.GET.get('teacher')
    student_id = request.GET.get('student')
    month = request.GET.get('month')
    status = request.GET.get('status')
    if year: qs = qs.filter(session__term__school_year=year)
    if semester: qs = qs.filter(session__term_id=semester)
    if subject: qs = qs.filter(session__class_subject__subject_id=subject)
    if teacher: qs = qs.filter(session__class_subject__teacher_id=teacher)
    if student_id: qs = qs.filter(enrollment__student_id=student_id)
    if month and month.isdigit(): qs = qs.filter(session__session_date__month=int(month))
    if status: qs = qs.filter(status=status)
    records = list(qs.order_by('-session__session_date', 'session__period'))
    policy = AttendancePolicy.objects.filter(school_year=year).first() if year else None
    policies = {p.school_year: p for p in AttendancePolicy.objects.filter(school_year__in=years)}
    included = [r for r in records if not (r.status == 'E' and policies.get(r.session.term.school_year, policy) and policies.get(r.session.term.school_year, policy).exclude_excused) and not (r.status == 'L' and policies.get(r.session.term.school_year, policy) and policies.get(r.session.term.school_year, policy).exclude_late)]
    counts = {code: sum(r.status == code for r in records) for code, _ in AnnualAttendanceRecord.Status.choices}
    counts['attended'] = counts['P'] + counts['L']
    percentage = round(100 * sum(r.status == 'P' for r in included) / len(included), 1) if included else None
    months = {}
    by_subject = {}
    for record in records:
        key = record.session.session_date.strftime('%Y-%m')
        year_policy = policies.get(record.session.term.school_year)
        eligible = not (record.status == 'E' and year_policy and year_policy.exclude_excused) and not (record.status == 'L' and year_policy and year_policy.exclude_late)
        months.setdefault(key, []).append((record.status, eligible))
        label = record.session.class_subject.subject.name
        by_subject.setdefault(label, []).append((record.status, eligible))
    month_labels = sorted(months)
    month_values = [round(100 * sum(s == 'P' for s,e in months[m] if e) / sum(e for _,e in months[m]), 1) if sum(e for _,e in months[m]) else 0 for m in month_labels]
    subject_labels = sorted(by_subject)
    subject_values = [round(100 * sum(s == 'P' for s,e in by_subject[m] if e) / sum(e for _,e in by_subject[m]), 1) if sum(e for _,e in by_subject[m]) else 0 for m in subject_labels]
    subjects = ClassSubject.objects.filter(academic_class__enrollments__student=student).values('subject_id', 'subject__name').distinct()
    terms = AcademicTerm.objects.filter(school_year__in=years).order_by('-school_year', 'sort_order')
    current_enrollment = AnnualEnrollment.objects.filter(student=student, status=AnnualEnrollment.Status.ACTIVE).select_related('academic_class').order_by('-academic_class__school_year').first()
    return render(request, 'school/student_annual_attendance.html', {
        'student': student, 'records': records, 'years': years, 'year': year, 'terms': terms,
        'current_enrollment': current_enrollment,
        'selected_term': semester, 'subjects': subjects, 'selected_subject': subject,
        'month': month, 'selected_status': status, 'counts': counts, 'percentage': percentage,
        'status_choices': AnnualAttendanceRecord.Status.choices,
        'attendance_alerts': AttendanceAlert.objects.filter(student=student, read=False).select_related('attendance__session__class_subject__subject')[:10],
        'months': [(i, date(2020, i, 1).strftime('%B')) for i in range(1, 13)],
        'chart_data': json.dumps({'months': month_labels, 'monthly': month_values,
                                  'subjects': subject_labels, 'subject_pct': subject_values,
                                  'distribution': [counts[k] for k in ['P','A','L','E']]}),
    })


@login_required
def admin_attendance_analytics(request):
    if not request.user.is_school_admin:
        raise Http404()
    qs = AnnualAttendanceRecord.objects.select_related(
        'enrollment__student', 'enrollment__academic_class', 'session__term',
        'session__class_subject__academic_class', 'session__class_subject__subject',
    )
    years = list(AcademicTerm.objects.values_list('school_year', flat=True).distinct().order_by('-school_year'))
    year = request.GET.get('year')
    term = request.GET.get('term')
    grade = request.GET.get('grade')
    section = request.GET.get('section')
    subject = request.GET.get('subject')
    teacher = request.GET.get('teacher')
    student_id = request.GET.get('student')
    start, end = request.GET.get('start'), request.GET.get('end')
    if start:
        try: date.fromisoformat(start)
        except ValueError: start = None
    if end:
        try: date.fromisoformat(end)
        except ValueError: end = None
    if year: qs = qs.filter(session__term__school_year=year)
    if term: qs = qs.filter(session__term_id=term)
    if grade: qs = qs.filter(enrollment__academic_class__grade_level=grade)
    if section: qs = qs.filter(enrollment__academic_class_id=section)
    if subject: qs = qs.filter(session__class_subject__subject_id=subject)
    if start: qs = qs.filter(session__session_date__gte=start)
    if end: qs = qs.filter(session__session_date__lte=end)
    records = list(qs.order_by('-session__session_date'))
    if request.method == 'POST':
        if request.POST.get('save_policy'):
            policy_year = request.POST.get('school_year')
            if policy_year not in years:
                raise Http404()
            AttendancePolicy.objects.update_or_create(
                school_year=policy_year,
                defaults={'exclude_excused': request.POST.get('exclude_excused') == 'on',
                          'exclude_late': request.POST.get('exclude_late') == 'on'},
            )
            messages.success(request, 'Attendance calculation policy saved.')
            return redirect(request.get_full_path())
        record = get_object_or_404(qs, pk=request.POST.get('record'))
        status_value = request.POST.get('status', '')
        if status_value not in dict(AnnualAttendanceRecord.Status.choices):
            messages.error(request, 'Choose a valid attendance status.')
        else:
            before = (record.status, record.reason, record.custom_reason, record.notes)
            record.status = status_value
            record.reason = request.POST.get('reason', '')[:20]
            record.custom_reason = request.POST.get('custom_reason', '').strip()[:200]
            record.notes = request.POST.get('notes', '').strip()[:500]
            record.recorded_by = request.user
            record.full_clean()
            after = (record.status, record.reason, record.custom_reason, record.notes)
            if before != after:
                AttendanceCorrection.objects.create(
                    attendance=record, old_status=before[0], old_reason=before[1],
                    old_custom_reason=before[2], old_notes=before[3], corrected_by=request.user,
                )
                AttendanceAlert.objects.create(attendance=record, student=record.enrollment.student, kind=AttendanceAlert.Kind.CORRECTED)
                record.save()
                messages.success(request, 'Attendance corrected. The previous value was added to the audit history.')
        return redirect(request.get_full_path())
    counts = Counter(r.status for r in records)
    policies = {p.school_year: p for p in AttendancePolicy.objects.filter(school_year__in=years)}
    policy = policies.get(year) if year else None
    included = [r for r in records if not (r.status == 'E' and policies.get(r.session.term.school_year) and policies[r.session.term.school_year].exclude_excused) and not (r.status == 'L' and policies.get(r.session.term.school_year) and policies[r.session.term.school_year].exclude_late)]
    pct = round(100 * sum(r.status == 'P' for r in included) / len(included), 1) if included else None
    daily, grade_map, section_map, month_map, students = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for r in records:
        present = 1 if r.status == 'P' else 0
        p = policies.get(r.session.term.school_year)
        eligible = not (r.status == 'E' and p and p.exclude_excused) and not (r.status == 'L' and p and p.exclude_late)
        if eligible:
            daily[str(r.session.session_date)].append(present)
            grade_map[r.enrollment.academic_class.grade_level].append(present)
            section_map[str(r.enrollment.academic_class)].append(present)
            month_map[r.session.session_date.strftime('%Y-%m')].append(present)
        students[r.enrollment.student_id].append(r)
    def mean_rows(mapping):
        return [(str(k), round(100 * sum(v) / len(v), 1)) for k, v in sorted(mapping.items()) if v]
    frequent = []
    for student_records in students.values():
        student = student_records[0].enrollment.student
        total = len(student_records)
        absent = sum(r.status == 'A' for r in student_records)
        if absent:
            student_eligible = [r for r in student_records if not (r.status == 'E' and policies.get(r.session.term.school_year) and policies[r.session.term.school_year].exclude_excused) and not (r.status == 'L' and policies.get(r.session.term.school_year) and policies[r.session.term.school_year].exclude_late)]
            frequent.append({'student': student, 'absent': absent,
                'academic_class': student_records[0].enrollment.academic_class,
                'excused': sum(r.status == 'E' for r in student_records),
                'unexcused': sum(r.status == 'A' for r in student_records),
                'pct': round(100 * sum(r.status == 'P' for r in student_eligible)/len(student_eligible), 1) if student_eligible else None})
    frequent.sort(key=lambda r: (-r['absent'], r['student'].last_name))
    chart_data = json.dumps({
        'daily_labels': [x[0] for x in mean_rows(daily)], 'daily': [x[1] for x in mean_rows(daily)],
        'grades': [x[0] for x in mean_rows(grade_map)], 'grade_pct': [x[1] for x in mean_rows(grade_map)],
        'sections': [x[0] for x in mean_rows(section_map)], 'section_pct': [x[1] for x in mean_rows(section_map)],
        'months': [x[0] for x in mean_rows(month_map)], 'monthly': [x[1] for x in mean_rows(month_map)],
        'distribution': [counts[k] for k in ['P','A','L','E']],
    })
    if request.GET.get('export') == 'xlsx':
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
        from io import BytesIO
        wb = Workbook(); ws = wb.active; ws.title = 'Attendance'
        ws.append(['Student', 'ID', 'Grade / section', 'Date', 'Subject', 'Teacher', 'Status', 'Reason', 'Notes'])
        for r in records:
            ws.append([r.enrollment.student.full_name, r.enrollment.student.student_id, str(r.enrollment.academic_class), r.session.session_date.isoformat(), r.session.class_subject.subject.name, str(r.session.class_subject.teacher), r.get_status_display(), r.reason_display, r.notes])
        for col in ws.columns:
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(35, max(12, max(len(str(c.value or '')) for c in col)+2))
        buf = BytesIO(); wb.save(buf); response = HttpResponse(buf.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename="attendance-report.xlsx"'; return response
    if request.GET.get('export') == 'pdf':
        from .learning_tasks import _result_pdf
        lines = ['ATTENDANCE REPORT', f'Filters: {year or "all years"} · grade {grade or "all"}', f'Records: {len(records)} · Overall attendance: {pct if pct is not None else "—"}%']
        lines += [f'{r.session.session_date} · {r.enrollment.student.full_name} · {r.enrollment.academic_class} · {r.session.class_subject.subject.name} · {r.get_status_display()} · {r.reason_display}' for r in records]
        return HttpResponse(_result_pdf(lines), content_type='application/pdf')
    return render(request, 'analytics/attendance_dashboard.html', {
        'records': records, 'counts': counts, 'percentage': pct, 'years': years, 'year': year,
        'terms': AcademicTerm.objects.filter(school_year=year).order_by('sort_order') if year else AcademicTerm.objects.all(),
        'classes': ClassSubject.objects.values('academic_class_id','academic_class__grade_level','academic_class__section_code').distinct(),
        'subjects': ClassSubject.objects.values('subject_id','subject__name').distinct(),
        'teachers': ClassSubject.objects.values('teacher_id','teacher__user__first_name','teacher__user__last_name').distinct(),
        'students': AnnualEnrollment.objects.values('student_id','student__first_name','student__last_name','student__student_id').distinct(),
        'grade': grade, 'section': section, 'subject': subject, 'teacher': teacher, 'student_id': student_id, 'start': start, 'end': end,
        'chart_data': chart_data, 'frequent': frequent[:30],
        'status_choices': AnnualAttendanceRecord.Status.choices,
        'reason_choices': AnnualAttendanceRecord.Reason.choices,
        'policy': policy,
        'registered_count': AnnualEnrollment.objects.filter(
            **({'academic_class__school_year': year} if year else {}),
            **({'academic_class__grade_level': grade} if grade else {}),
            **({'academic_class_id': section} if section else {}),
            status=AnnualEnrollment.Status.ACTIVE,
        ).values('student_id').distinct().count(),
    })
