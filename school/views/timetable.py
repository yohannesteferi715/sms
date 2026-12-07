"""Class timetable grids and role-scoped schedule views.

A timetable is a weekly grid (Monday to Friday) per academic class. Each
period slot carries a type and an optional subject+teacher offering, so an
administrator can insert what each section has at each period.
"""

import textwrap
import unicodedata

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from ..forms.timetable_forms import TimetableSlotForm
from ..models import (
    AcademicClass,
    AnnualEnrollment,
    ClassSubject,
    TeacherProfile,
    TimetableSlot,
)
from .access import require_portal_student


WEEKDAYS = list(TimetableSlot.Weekday.choices[:5])


def _slot_grid(academic_class):
    """Return (period_rows, slots_by_slot) for a class timetable grid.

    period_rows: list of {'number': n, 'label': 'Period n'} for periods 1..8.
    slots_by_slot: {(weekday, period_number): TimetableSlot}.
    """
    max_period = 8
    slots = list(
        TimetableSlot.objects.filter(academic_class=academic_class)
        .select_related('class_subject__subject', 'class_subject__teacher__user')
    )
    slots_by_slot = {(s.weekday, s.period_number): s for s in slots}
    period_rows = []
    for n in range(1, max_period + 1):
        period_rows.append({'number': n, 'label': f'Period {n}'})
    return period_rows, slots_by_slot


@login_required
def admin_timetable(request):
    """Admin landing page: pick an academic class to build its timetable."""
    if not request.user.is_school_admin:
        raise Http404()
    academic_classes = (
        AcademicClass.objects.all()
        .select_related()
        .order_by('school_year', 'grade_level', 'section_code')
    )
    selected_year = request.GET.get('year', '')
    grade = request.GET.get('grade', '')
    section = request.GET.get('section', '')
    if selected_year:
        academic_classes = academic_classes.filter(school_year=selected_year)
    if grade:
        academic_classes = academic_classes.filter(grade_level=grade)
    if section:
        academic_classes = academic_classes.filter(section_code__iexact=section)
    return render(
        request,
        'school/timetable_admin.html',
        {
            'academic_classes': academic_classes,
            'years': AcademicClass.objects.order_by('-school_year')
            .values_list('school_year', flat=True)
            .distinct(),
            'selected_year': selected_year,
            'grade': grade,
            'section': section,
            'weekdays': WEEKDAYS,
        },
    )


@login_required
def class_timetable(request, pk):
    """Manage one academic class's weekly timetable grid (admin only)."""
    if not request.user.is_school_admin:
        raise Http404()
    academic_class = get_object_or_404(AcademicClass, pk=pk)
    period_rows, slots_by_slot = _slot_grid(academic_class)
    edit_id = request.GET.get('edit')
    slot_instance = (
        get_object_or_404(TimetableSlot, pk=edit_id, academic_class=academic_class) if edit_id else None
    )

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_slot':
            form = TimetableSlotForm(request.POST, academic_class=academic_class)
            if form.is_valid():
                try:
                    with transaction.atomic():
                        form.instance.full_clean()
                        form.save()
                    messages.success(request, 'Timetable slot saved.')
                except ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    return redirect('school:class_timetable', pk=pk)
        elif action == 'update_slot':
            if slot_instance is None:
                raise Http404()
            form = TimetableSlotForm(request.POST, instance=slot_instance, academic_class=academic_class)
            if form.is_valid():
                try:
                    with transaction.atomic():
                        form.instance.full_clean()
                        form.save()
                    messages.success(request, 'Timetable slot updated.')
                except ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    return redirect('school:class_timetable', pk=pk)
        elif action == 'delete_slot':
            if slot_instance is None:
                raise Http404()
            slot_instance.delete()
            messages.success(request, 'Timetable slot removed.')
            return redirect('school:class_timetable', pk=pk)
        else:
            raise Http404()
    else:
        initial = {}
        if not slot_instance:
            for name in ('weekday', 'period_number', 'kind'):
                val = request.GET.get(name)
                if val is not None:
                    initial[name] = val
        form = TimetableSlotForm(
            instance=slot_instance,
            academic_class=academic_class,
            initial=initial or None,
        )

    grid = []
    for row in period_rows:
        cells = []
        for weekday, _label in WEEKDAYS:
            slot = slots_by_slot.get((weekday, row['number']))
            cells.append({'day': weekday, 'day_label': dict(WEEKDAYS)[weekday], 'slot': slot})
        grid.append({'period': row, 'cells': cells})

    return render(
        request,
        'school/class_timetable.html',
        {
            'academic_class': academic_class,
            'period_rows': period_rows,
            'grid': grid,
            'form': form,
            'editing': slot_instance,
            'weekdays': WEEKDAYS,
        },
    )



@login_required
def teacher_timetable(request):
    """Teacher's own weekly timetable (slots of subjects they teach)."""
    if request.user.is_student_user:
        return redirect('school:student_timetable')
    if request.user.is_school_admin:
        return redirect('school:admin_timetable')
    try:
        teacher = request.user.teacher_profile
    except TeacherProfile.DoesNotExist:
        teacher = None
    slots = []
    if teacher is not None:
        slots = list(
            TimetableSlot.objects.filter(class_subject__teacher=teacher)
            .select_related('academic_class', 'class_subject__subject')
            .order_by('weekday', 'period_number')
        )
    grid = []
    for row in period_rows_placeholder():
        cells = []
        for weekday, _label in WEEKDAYS:
            cells.append(
                {
                    'day': weekday,
                    'day_label': dict(WEEKDAYS)[weekday],
                    'slots': [s for s in slots if s.weekday == weekday and s.period_number == row['number']],
                }
            )
        grid.append({'period': row, 'cells': cells})
    return render(
        request,
        'school/teacher_timetable.html',
        {'grid': grid, 'weekdays': WEEKDAYS, 'teacher': teacher},
    )


def period_rows_placeholder():
    return [{'number': n, 'label': f'Period {n}'} for n in range(1, 9)]


@login_required
def teacher_timetable_lesson(request, pk):
    """Detail for one timetable slot: which students are in that class."""
    if request.user.is_student_user:
        raise Http404()
    slot = get_object_or_404(
        TimetableSlot.objects.select_related('academic_class', 'class_subject__subject', 'class_subject__teacher__user'),
        pk=pk,
    )
    if not request.user.is_school_admin:
        try:
            if slot.class_subject.teacher_id != request.user.teacher_profile.pk:
                raise Http404()
        except TeacherProfile.DoesNotExist:
            raise Http404()
    enrollments = AnnualEnrollment.objects.filter(
        academic_class=slot.academic_class,
        status=AnnualEnrollment.Status.ACTIVE,
    ).select_related('student').order_by('student__last_name', 'student__first_name')
    return render(
        request,
        'school/timetable_lesson.html',
        {
            'slot': slot,
            'academic_class': slot.academic_class,
            'enrollments': enrollments,
        },
    )


@login_required
def student_timetable(request):
    """Student portal: the published weekly timetable for their enrolled class."""
    student, response = require_portal_student(request)
    if response is not None:
        return response
    enrollment = (
        AnnualEnrollment.objects.filter(student=student, status=AnnualEnrollment.Status.ACTIVE)
        .select_related('academic_class')
        .order_by('-academic_class__school_year')
        .first()
    )
    slots = []
    academic_class = None
    if enrollment:
        academic_class = enrollment.academic_class
        slots = list(
            TimetableSlot.objects.filter(academic_class=academic_class)
            .select_related('class_subject__subject', 'class_subject__teacher__user')
            .order_by('weekday', 'period_number')
        )
    grid = []
    for row in period_rows_placeholder():
        cells = []
        for weekday, _label in WEEKDAYS:
            cells.append(
                {
                    'day': weekday,
                    'day_label': dict(WEEKDAYS)[weekday],
                    'slots': [s for s in slots if s.weekday == weekday and s.period_number == row['number']],
                }
            )
        grid.append({'period': row, 'cells': cells})
    return render(
        request,
        'school/student_timetable.html',
        {
            'student': student,
            'enrollment': enrollment,
            'academic_class': academic_class,
            'grid': grid,
            'weekdays': WEEKDAYS,
        },
    )


def _pdf_escape(value):
    return (
        unicodedata.normalize('NFKD', str(value))
        .encode('ascii', 'ignore')
        .decode('ascii')
        .replace('\\', '\\\\')
        .replace('(', '\\(')
        .replace(')', '\\)')
    )


def _pdf_wrap(value, width):
    return textwrap.wrap(_pdf_escape(value), width=width) or ['']


def _pdf_text_width(text, size):
    """Rough width estimate for Helvetica text (points) for centering."""
    return size * 0.52 * len(text)


def _timetable_pdf_bytes(academic_class, grid, weekdays, generated_on):
    """Build a dependency-free single-page PDF (raw PDF 1.4) of one class timetable."""
    commands = []
    # Header block
    commands.append('BT /F2 13 Tf 50 750 Td (RIVERSIDE HIGH SCHOOL) Tj ET')
    commands.append('BT /F1 10 Tf 50 736 Td (Student Information System) Tj ET')
    commands.append('BT /F2 15 Tf 50 708 Td (Weekly Timetable) Tj ET')
    commands.append(
        f'BT /F1 9 Tf 50 692 Td ({_pdf_escape(str(academic_class.school_year) + " · Grade " + str(academic_class.grade_level) + " · " + str(academic_class.section_code))}) Tj ET'
    )
    commands.append(f'BT /F1 9 Tf 50 680 Td (Monday to Friday) Tj ET')
    commands.append(f'BT /F1 8 Tf 50 668 Td (Generated {generated_on}) Tj ET')

    # Table geometry (centered on page)
    x0 = 50
    col_w_period = 56
    col_w_day = 92
    n_days = len(weekdays)
    col_x = [x0 + col_w_period + i * col_w_day for i in range(n_days)]
    xs = [x0] + col_x
    widths = [col_w_period] + [col_w_day] * n_days
    total_w = col_w_period + n_days * col_w_day

    header_cells = ['Period'] + [label for _v, label in weekdays]
    header_h = 22

    # Compute row blocks and cell text lines (already pdf-escaped)
    row_blocks = []
    for row in grid:
        per_lines = _pdf_wrap(f'Period {row["period"]["number"]}', 14)
        cell_lines = [per_lines]
        max_lines = len(per_lines)
        for cell in row['cells']:
            if cell['slot']:
                slot = cell['slot']
                lines = [slot.get_kind_display()]
                if slot.class_subject:
                    lines.append(f'{slot.class_subject.subject.code} · {slot.class_subject.subject.name}')
                    lines.append(str(slot.class_subject.teacher))
                else:
                    lines.append('No subject')
                if slot.room:
                    lines.append(slot.room)
            else:
                lines = ['—']
            wrapped = []
            for ln in lines:
                wrapped.extend(_pdf_wrap(ln, 18))
            cell_lines.append(wrapped)
            max_lines = max(max_lines, len(wrapped))
        row_h = max_lines * 9.5 + 8
        row_blocks.append((cell_lines, row_h))

    total_h = header_h + sum(rh for _, rh in row_blocks)
    table_top = 640
    table_bottom = table_top - total_h

    # Full table border
    commands.append(f'{x0} {table_bottom} {total_w} {total_h} re S')
    # Header fill (gray)
    commands.append(f'0.85 0.85 0.85 rg {x0} {table_top-header_h} {total_w} {header_h} re f')
    # Vertical lines
    cx = x0
    for w in widths:
        commands.append(f'{cx} {table_bottom} {cx} {table_top} m S')
        cx += w
    commands.append(f'{cx} {table_bottom} {cx} {table_top} m S')
    # Header bottom line
    commands.append(f'{x0} {table_top-header_h} {x0 + total_w} {table_top-header_h} m S')
    # Header text centered
    cx = x0
    for i, h in enumerate(header_cells):
        tw = _pdf_text_width(h, 9)
        commands.append(f'BT /F2 9 Tf {cx + (widths[i]-tw)/2} {table_top-14} Td ({_pdf_escape(h)}) Tj ET')
        cx += widths[i]

    # Rows
    cur_y = table_top - header_h
    for cell_lines, row_h in row_blocks:
        commands.append(f'{x0} {cur_y-row_h} {total_w} {row_h} re S')
        cx = x0
        for w in widths:
            commands.append(f'{cx} {cur_y-row_h} {cx} {cur_y} m S')
            cx += w
        commands.append(f'{cx} {cur_y-row_h} {cx} {cur_y} m S')
        # row bottom line
        commands.append(f'{x0} {cur_y-row_h} {x0 + total_w} {cur_y-row_h} m S')
        # period cell text centered (top-down within cell)
        cx = x0
        ty = cur_y - 10
        for ln in cell_lines[0]:
            tw = _pdf_text_width(ln, 7.5)
            commands.append(f'BT /F1 7.5 Tf {cx + (widths[0]-tw)/2} {ty} Td ({ln}) Tj ET')
            ty -= 9.5
        # day cells text centered (top-down within cell)
        for ci, wrapped in enumerate(cell_lines[1:], start=1):
            cx = xs[ci]
            ty = cur_y - 10
            for ln in wrapped:
                tw = _pdf_text_width(ln, 7.5)
                commands.append(f'BT /F1 7.5 Tf {cx + (widths[ci]-tw)/2} {ty} Td ({ln}) Tj ET')
                ty -= 9.5
        cur_y -= row_h

    stream = '\n'.join(commands).encode('ascii')
    return _assemble_pdf(stream)


def _assemble_pdf(content_stream):
    """Wrap a content stream into a minimal single-page PDF document."""
    objects = [b'']
    objects.append(b'<< /Type /Catalog /Pages 2 0 R >>')
    objects.append(b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>')
    objects.append(
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
        b'/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> /Contents 4 0 R >>'
    )
    objects.append(b'<< /Length %d >>\nstream\n' % len(content_stream) + content_stream + b'\nendstream')
    objects.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    objects.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>')
    output = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for index, obj in enumerate(objects[1:], start=1):
        offsets.append(len(output))
        output.extend(f'{index} 0 obj\n'.encode() + obj + b'\nendobj\n')
    xref = len(output)
    output.extend(f'xref\n0 {len(objects)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:
        output.extend(f'{offset:010d} 00000 n \n'.encode())
    output.extend(f'trailer\n<< /Size {len(objects)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'.encode())
    return bytes(output)


@login_required
def export_class_timetable_pdf(request, pk):
    """Export one class's weekly timetable directly as a PDF file."""
    if not request.user.is_school_admin:
        raise Http404()
    academic_class = get_object_or_404(AcademicClass, pk=pk)
    period_rows, slots_by_slot = _slot_grid(academic_class)
    grid = []
    for row in period_rows:
        cells = []
        for weekday, _label in WEEKDAYS:
            slot = slots_by_slot.get((weekday, row['number']))
            cells.append({'day': weekday, 'day_label': dict(WEEKDAYS)[weekday], 'slot': slot})
        grid.append({'period': row, 'cells': cells})
    pdf = _timetable_pdf_bytes(academic_class, grid, WEEKDAYS, timezone.now().strftime('%b %d, %Y'))
    filename = f'timetable_{academic_class.school_year}_G{academic_class.grade_level}_{academic_class.section_code}.pdf'
    return HttpResponse(pdf, content_type='application/pdf', headers={
        'Content-Disposition': f'attachment; filename="{filename}"',
    })
