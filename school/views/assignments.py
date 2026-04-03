"""Assignments and grade entry."""

import csv
import re
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import UpdateView
from openpyxl import load_workbook

from ..forms import AssignmentForm
from ..models import Assignment, Grade, GradeFeedbackNotification
from .access import ensure_staff_not_student, sections_for_user
from .mixins import StaffMixin


def _normalize_excel_header(val):
    if val is None:
        return ''
    s = str(val).strip().lower()
    s = re.sub(r'\s+', '_', s)
    return s


def _excel_col_map(header_row):
    """Map canonical keys to column index."""
    header = [_normalize_excel_header(c) for c in header_row]
    aliases = {
        'student_id': {'student_id', 'id', 'studentid', 'sis_id', 'student_number'},
        'points': {'points', 'score', 'mark', 'grade', 'pts'},
        'comment': {'comment', 'feedback', 'note', 'teacher_comment'},
    }
    out = {}
    for key, names in aliases.items():
        for i, h in enumerate(header):
            if h in names:
                out[key] = i
                break
    return out


def _import_grades_from_excel(uploaded, assignment, enrollments):
    """Parse .xlsx; return (updated_count, errors)."""
    errors = []
    try:
        wb = load_workbook(BytesIO(uploaded.read()), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        return 0, [f'Could not read Excel file: {exc}']
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return 0, ['The spreadsheet is empty.']
    col = _excel_col_map(rows[0])
    if 'student_id' not in col or 'points' not in col:
        return 0, [
            'First row must include columns for student ID and points. '
            'Use headers like: student_id, points, comment (optional).'
        ]
    sid_i, pts_i = col['student_id'], col['points']
    cmt_i = col.get('comment')

    def cell(r, i):
        if r is None or i is None or i >= len(r):
            return None
        return r[i]

    by_sid = {e.student.student_id.strip().upper(): e for e in enrollments}
    updated = 0
    for row in rows[1:]:
        if row is None or all(c is None or str(c).strip() == '' for c in row):
            continue
        raw_sid = cell(row, sid_i)
        if raw_sid is None:
            continue
        sid = str(raw_sid).strip().upper()
        en = by_sid.get(sid)
        if not en:
            errors.append(f'Unknown student_id in file: {raw_sid}')
            continue
        raw_pts = cell(row, pts_i)
        if raw_pts is None or str(raw_pts).strip() == '':
            Grade.objects.filter(enrollment=en, assignment=assignment).delete()
            updated += 1
            continue
        try:
            pts = Decimal(str(raw_pts).strip())
        except InvalidOperation:
            errors.append(f'Invalid points for {sid}: {raw_pts}')
            continue
        cmt = ''
        raw_cmt = cell(row, cmt_i) if cmt_i is not None else None
        if raw_cmt is not None:
            cmt = str(raw_cmt).strip()[:500]
        old = Grade.objects.filter(enrollment=en, assignment=assignment).first()
        defaults = {'points': pts, 'comment': cmt}
        if old and (old.points != pts or (old.comment or '') != cmt):
            defaults['student_acknowledgment'] = Grade.StudentAcknowledgment.PENDING
            defaults['student_comment_to_teacher'] = ''
            defaults['responded_at'] = None
        Grade.objects.update_or_create(
            enrollment=en,
            assignment=assignment,
            defaults=defaults,
        )
        updated += 1
    return updated, errors


def _grade_defaults_if_changed(old, pts, comment_slice):
    """Return extra defaults when teacher edits score so student must re-acknowledge."""
    defaults = {'points': pts, 'comment': comment_slice}
    if old:
        oc = old.comment or ''
        if old.points != pts or oc != comment_slice:
            defaults['student_acknowledgment'] = Grade.StudentAcknowledgment.PENDING
            defaults['student_comment_to_teacher'] = ''
            defaults['responded_at'] = None
    return defaults


class AssignmentUpdateView(StaffMixin, UpdateView):
    model = Assignment
    form_class = AssignmentForm
    template_name = 'school/assignment_form.html'

    def get_queryset(self):
        sec_ids = sections_for_user(self.request.user).values_list('pk', flat=True)
        return Assignment.objects.filter(section_id__in=sec_ids).select_related('section')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['section'] = self.object.section
        return kwargs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['section'] = self.object.section
        return ctx

    def get_success_url(self):
        return reverse('school:section_assignments', kwargs={'pk': self.object.section_id})


@login_required
def assignment_grades(request, pk):
    ensure_staff_not_student(request)
    assignment = get_object_or_404(Assignment.objects.select_related('section'), pk=pk)
    section = assignment.section
    if not sections_for_user(request.user).filter(pk=section.pk).exists():
        raise Http404()

    enrollments = list(section.enrollments.select_related('student'))
    grade_map = {
        g.enrollment_id: g
        for g in Grade.objects.filter(assignment=assignment, enrollment__in=[e.pk for e in enrollments])
    }

    if request.method == 'POST':
        if request.POST.get('excel_import'):
            up_file = request.FILES.get('excel_file')
            if not up_file:
                messages.error(request, 'Choose an Excel file (.xlsx) to upload.')
            elif not str(up_file.name).lower().endswith('.xlsx'):
                messages.error(request, 'Only .xlsx files are supported.')
            else:
                n, errs = _import_grades_from_excel(up_file, assignment, enrollments)
                if n:
                    messages.success(request, f'Imported or updated {n} row(s) from Excel.')
                for e in errs[:12]:
                    messages.warning(request, e)
                if len(errs) > 12:
                    messages.warning(request, f'…and {len(errs) - 12} more issues.')
            return redirect('school:assignment_grades', pk=assignment.pk)

        for en in enrollments:
            raw = request.POST.get(f'points_{en.pk}', '').strip()
            comment = request.POST.get(f'comment_{en.pk}', '').strip()
            comment_slice = comment[:500]
            if raw == '':
                Grade.objects.filter(enrollment=en, assignment=assignment).delete()
            else:
                try:
                    pts = Decimal(raw)
                except InvalidOperation:
                    continue
                old = Grade.objects.filter(enrollment=en, assignment=assignment).first()
                defaults = _grade_defaults_if_changed(old, pts, comment_slice)
                Grade.objects.update_or_create(
                    enrollment=en,
                    assignment=assignment,
                    defaults=defaults,
                )
        assignment.grades_published = 'grades_published' in request.POST
        assignment.save(update_fields=['grades_published'])
        messages.success(request, 'Grades saved.')
        return redirect('school:assignment_grades', pk=assignment.pk)

    rows = []
    for en in enrollments:
        g = grade_map.get(en.pk)
        rows.append({'enrollment': en, 'grade': g})
    return render(
        request,
        'school/assignment_grades.html',
        {'assignment': assignment, 'section': section, 'rows': rows},
    )


@login_required
def assignment_grades_csv(request, pk):
    ensure_staff_not_student(request)
    assignment = get_object_or_404(Assignment.objects.select_related('section'), pk=pk)
    section = assignment.section
    if not sections_for_user(request.user).filter(pk=section.pk).exists():
        raise Http404()

    enrollments = list(
        section.enrollments.select_related('student').order_by('student__last_name', 'student__first_name')
    )
    grade_map = {
        g.enrollment_id: g
        for g in Grade.objects.filter(assignment=assignment, enrollment__in=[x.pk for x in enrollments])
    }
    max_pts = assignment.max_points
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    safe_title = ''.join(c if c.isalnum() or c in ' -_' else '_' for c in assignment.title)[:60]
    response['Content-Disposition'] = f'attachment; filename="grades_{safe_title}_{assignment.pk}.csv"'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow(['student_id', 'last_name', 'first_name', 'points', 'max_points', 'percent', 'comment'])
    for en in enrollments:
        g = grade_map.get(en.pk)
        pts = g.points if g and g.points is not None else ''
        pct = ''
        if g and g.points is not None and max_pts and max_pts > 0:
            pct = f'{(g.points / max_pts * 100):.1f}'
        writer.writerow(
            [
                en.student.student_id,
                en.student.last_name,
                en.student.first_name,
                pts,
                max_pts,
                pct,
                (g.comment if g else ''),
            ]
        )
    return response


@login_required
def grade_feedback_notification_read(request, pk):
    ensure_staff_not_student(request)
    note = get_object_or_404(
        GradeFeedbackNotification.objects.select_related('grade__assignment'),
        pk=pk,
        recipient=request.user,
    )
    note.read = True
    note.save(update_fields=['read'])
    return redirect('school:assignment_grades', pk=note.grade.assignment_id)
