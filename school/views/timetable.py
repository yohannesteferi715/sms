"""Versioned class timetables and role-scoped schedule views."""

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from ..forms.timetable_forms import SchoolPeriodForm, TimetableEntryForm, TimetableVersionDatesForm
from ..models import (
    AcademicClass,
    AnnualEnrollment,
    AttendanceSession,
    SchoolPeriod,
    TeacherProfile,
    TimetableEntry,
    TimetableVersion,
    TimetableVersionPeriod,
)
from .access import require_portal_student


def _period_snapshot(version, period, *, display_order=None):
    return TimetableVersionPeriod.objects.create(
        version=version,
        name=period.name,
        starts_at=period.starts_at,
        ends_at=period.ends_at,
        kind=period.kind,
        display_order=display_order if display_order is not None else period.display_order,
    )


@login_required
def admin_timetable(request):
    if not request.user.is_school_admin:
        raise Http404()
    today = timezone.localdate()
    academic_classes = AcademicClass.objects.all()
    selected_year = request.GET.get('year', '')
    grade = request.GET.get('grade', '')
    section = request.GET.get('section', '')
    teacher_id = request.GET.get('teacher', '')
    weekday = request.GET.get('day', '')
    mode = request.GET.get('view', 'class')
    if selected_year:
        academic_classes = academic_classes.filter(school_year=selected_year)
    if grade:
        academic_classes = academic_classes.filter(grade_level=grade)
    if section:
        academic_classes = academic_classes.filter(section_code__iexact=section)
    entries = TimetableEntry.objects.filter(
        version__state=TimetableVersion.State.PUBLISHED,
        version__effective_from__lte=today,
    ).filter(
        version__effective_to__isnull=True,
    ) | TimetableEntry.objects.filter(
        version__state=TimetableVersion.State.PUBLISHED,
        version__effective_from__lte=today,
        version__effective_to__gte=today,
    )
    entries = entries.select_related(
        'version__academic_class', 'period', 'class_subject__subject', 'teacher__user'
    )
    if selected_year:
        entries = entries.filter(version__academic_class__school_year=selected_year)
    if grade:
        entries = entries.filter(version__academic_class__grade_level=grade)
    if section:
        entries = entries.filter(version__academic_class__section_code__iexact=section)
    if teacher_id:
        entries = entries.filter(teacher_id=teacher_id)
    if weekday != '':
        try:
            entries = entries.filter(weekday=int(weekday))
        except ValueError:
            weekday = ''
    if mode == 'teacher':
        entries = entries.order_by('teacher__user__last_name', 'weekday', 'period__display_order')
    else:
        entries = entries.order_by('version__academic_class__grade_level', 'version__academic_class__section_code', 'weekday', 'period__display_order')
    return render(request, 'school/timetable_admin.html', {
        'academic_classes': academic_classes,
        'entries': entries,
        'years': AcademicClass.objects.order_by('-school_year').values_list('school_year', flat=True).distinct(),
        'teachers': TeacherProfile.objects.select_related('user').order_by('user__last_name', 'user__first_name'),
        'days': TimetableEntry.Weekday.choices,
        'selected_year': selected_year,
        'grade': grade,
        'section': section,
        'teacher_id': teacher_id,
        'weekday': weekday,
        'mode': mode,
    })


@login_required
def class_timetable(request, pk):
    if not request.user.is_school_admin:
        raise Http404()
    academic_class = get_object_or_404(AcademicClass, pk=pk)
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_draft':
            if not academic_class.is_active:
                messages.error(request, 'This class is archived. Reactivate it before drafting a new timetable.')
                return redirect('school:class_timetable', pk=pk)
            if academic_class.timetable_versions.filter(state=TimetableVersion.State.DRAFT).exists():
                messages.error(request, 'This class already has a draft timetable. Edit that draft before creating another.')
                return redirect('school:class_timetable', pk=pk)
            from_date = request.POST.get('effective_from')
            try:
                start_date = date.fromisoformat(from_date)
            except (TypeError, ValueError):
                start_date = None
            if not start_date:
                messages.error(request, 'Choose a valid effective date for the draft timetable.')
                return redirect('school:class_timetable', pk=pk)
            active_periods = list(SchoolPeriod.objects.filter(is_active=True))
            if not active_periods:
                messages.error(request, 'Configure at least one active period before creating a timetable.')
                return redirect('school:period_list')
            source = academic_class.timetable_versions.filter(state=TimetableVersion.State.PUBLISHED).first()
            with transaction.atomic():
                version = TimetableVersion.objects.create(
                    academic_class=academic_class,
                    effective_from=start_date,
                    created_by=request.user,
                )
                period_map = {}
                if source:
                    for old_period in source.periods.all():
                        period_map[old_period.pk] = TimetableVersionPeriod.objects.create(
                            version=version,
                            name=old_period.name,
                            starts_at=old_period.starts_at,
                            ends_at=old_period.ends_at,
                            kind=old_period.kind,
                            display_order=old_period.display_order,
                        )
                    for old_entry in source.entries.select_related('period', 'class_subject'):
                        TimetableEntry.objects.create(
                            version=version,
                            weekday=old_entry.weekday,
                            period=period_map[old_entry.period_id],
                            class_subject=old_entry.class_subject,
                            room=old_entry.room,
                        )
                else:
                    for period in active_periods:
                        _period_snapshot(version, period)
            messages.success(request, 'Draft timetable created. Add or adjust lessons, then publish it.')
            return redirect(f"{redirect('school:class_timetable', pk=pk).url}?version={version.pk}")
        version_id = request.POST.get('version_id')
        version = get_object_or_404(TimetableVersion, pk=version_id, academic_class=academic_class)
        if action == 'add_entry':
            if version.state != TimetableVersion.State.DRAFT:
                raise Http404()
            form = TimetableEntryForm(request.POST, version=version)
            if form.is_valid():
                entry = form.save(commit=False)
                entry.version = version
                try:
                    entry.full_clean()
                    entry.save()
                    messages.success(request, 'Lesson added to the draft timetable.')
                except ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    return redirect(f'{request.path}?version={version.pk}')
            context = _class_timetable_context(academic_class, version, request, entry_form=form)
            return render(request, 'school/class_timetable.html', context)
        if action == 'delete_entry':
            if version.state != TimetableVersion.State.DRAFT:
                raise Http404()
            get_object_or_404(TimetableEntry, pk=request.POST.get('entry_id'), version=version).delete()
            messages.success(request, 'Lesson removed from the draft timetable.')
            return redirect(f'{request.path}?version={version.pk}')
        if action == 'save_dates':
            dates_form = TimetableVersionDatesForm(request.POST, instance=version)
            if dates_form.is_valid():
                dates_form.save()
                messages.success(request, 'Timetable effective dates saved.')
                return redirect(f'{request.path}?version={version.pk}')
            return render(request, 'school/class_timetable.html', _class_timetable_context(academic_class, version, request, dates_form=dates_form))
        if action == 'publish':
            if version.state != TimetableVersion.State.DRAFT:
                raise Http404()
            if not version.entries.exists():
                messages.error(request, 'Add at least one lesson before publishing this timetable.')
                return redirect(f'{request.path}?version={version.pk}')
            try:
                with transaction.atomic():
                    version.state = TimetableVersion.State.PUBLISHED
                    version.published_at = timezone.now()
                    version.full_clean()
                    for entry in version.entries.select_related('period', 'class_subject__teacher', 'class_subject__academic_class'):
                        entry.full_clean()
                    version.save()
            except ValidationError as exc:
                messages.error(request, 'Timetable was not published: ' + ' '.join(exc.messages))
            else:
                messages.success(request, 'Timetable published. Students and teachers will see it on its effective date.')
            return redirect(f'{request.path}?version={version.pk}')
        raise Http404()

    versions = academic_class.timetable_versions.prefetch_related('periods', 'entries__period', 'entries__class_subject__subject', 'entries__teacher__user')
    selected_id = request.GET.get('version')
    version = versions.filter(pk=selected_id).first() if selected_id else None
    if version is None:
        version = versions.filter(state=TimetableVersion.State.DRAFT).first()
    if version is None:
        version = versions.first()
    return render(request, 'school/class_timetable.html', _class_timetable_context(academic_class, version, request))


def _class_timetable_context(academic_class, version, request, entry_form=None, dates_form=None):
    versions = academic_class.timetable_versions.all()
    if version is None:
        entry_form = None
    elif entry_form is None and version.state == TimetableVersion.State.DRAFT:
        entry_form = TimetableEntryForm(version=version)
    if version is not None and dates_form is None:
        dates_form = TimetableVersionDatesForm(instance=version)
    entries = list(version.entries.select_related('period', 'class_subject__subject', 'teacher__user')) if version else []
    grid_rows = []
    weekdays = list(TimetableEntry.Weekday.choices[:5])
    if version:
        weekend_days = {entry.weekday for entry in entries if entry.weekday > 4}
        days = weekdays + [day for day in TimetableEntry.Weekday.choices if day[0] in weekend_days]
        entry_by_slot = {(entry.weekday, entry.period_id): entry for entry in entries}
        for period in version.periods.all():
            grid_rows.append({
                'period': period,
                'cells': [
                    {'day': day, 'entry': entry_by_slot.get((day[0], period.pk))}
                    for day in days
                ],
            })
    return {
        'academic_class': academic_class,
        'versions': versions,
        'version': version,
        'entries': entries,
        'grid_rows': grid_rows,
        'entry_form': entry_form,
        'dates_form': dates_form,
        'weekdays': days if version else weekdays,
    }


@login_required
def period_list(request):
    if not request.user.is_school_admin:
        raise Http404()
    edit_id = request.GET.get('edit')
    instance = get_object_or_404(SchoolPeriod, pk=edit_id) if edit_id else None
    if request.method == 'POST':
        edit_pk = request.POST.get('period_id')
        instance = get_object_or_404(SchoolPeriod, pk=edit_pk) if edit_pk else None
        form = SchoolPeriodForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, 'School period saved. Existing timetable versions keep their original times.')
            return redirect('school:period_list')
    else:
        form = SchoolPeriodForm(instance=instance)
    return render(request, 'school/period_list.html', {'periods': SchoolPeriod.objects.all(), 'form': form, 'editing': instance})


@login_required
def teacher_timetable(request):
    if request.user.is_student_user:
        return redirect('school:student_timetable')
    if request.user.is_school_admin:
        return redirect('school:admin_timetable')
    today = timezone.localdate()
    entries = TimetableEntry.objects.filter(
        version__state=TimetableVersion.State.PUBLISHED,
        version__effective_from__lte=today,
    ).filter(version__effective_to__isnull=True) | TimetableEntry.objects.filter(
        version__state=TimetableVersion.State.PUBLISHED,
        version__effective_from__lte=today,
        version__effective_to__gte=today,
    )
    if not request.user.is_school_admin:
        try:
            entries = entries.filter(teacher=request.user.teacher_profile)
        except TeacherProfile.DoesNotExist:
            entries = entries.none()
    entries = entries.select_related('version__academic_class', 'period', 'class_subject__subject', 'teacher__user').order_by('weekday', 'period__display_order', 'period__starts_at')
    return render(request, 'school/teacher_timetable.html', {'entries': entries, 'days': TimetableEntry.Weekday.choices})


@login_required
def teacher_timetable_lesson(request, pk):
    if request.user.is_student_user:
        raise Http404()
    if request.user.is_school_admin:
        return redirect('school:admin_timetable')
    entry = get_object_or_404(
        TimetableEntry.objects.select_related('version__academic_class', 'period', 'class_subject__subject', 'teacher__user'),
        pk=pk,
        version__state=TimetableVersion.State.PUBLISHED,
    )
    if not request.user.is_school_admin:
        try:
            if entry.teacher_id != request.user.teacher_profile.pk:
                raise Http404()
        except TeacherProfile.DoesNotExist:
            raise Http404()
    enrollments = AnnualEnrollment.objects.filter(
        academic_class=entry.version.academic_class,
        status=AnnualEnrollment.Status.ACTIVE,
    ).select_related('student').order_by('student__last_name', 'student__first_name')
    previous_sessions = AttendanceSession.objects.filter(
        class_subject=entry.class_subject
    ).select_related('term').prefetch_related('records').order_by('-session_date', '-period')[:20]
    return render(request, 'school/timetable_lesson.html', {
        'entry': entry,
        'enrollments': enrollments,
        'previous_sessions': previous_sessions,
    })


@login_required
def student_timetable(request):
    student, response = require_portal_student(request)
    if response is not None:
        return response
    today = timezone.localdate()
    enrollment = AnnualEnrollment.objects.filter(
        student=student,
        status=AnnualEnrollment.Status.ACTIVE,
        academic_class__is_active=True,
    ).select_related('academic_class').order_by('-academic_class__school_year').first()
    entries = []
    periods = []
    version = None
    if enrollment:
        versions = enrollment.academic_class.timetable_versions.filter(
            state=TimetableVersion.State.PUBLISHED,
            effective_from__lte=today,
        )
        version = (versions.filter(effective_to__isnull=True) | versions.filter(effective_to__gte=today)).order_by('-effective_from').first()
        if version:
            entries = list(version.entries.select_related('period', 'class_subject__subject', 'teacher__user').order_by('weekday', 'period__display_order'))
            periods = list(version.periods.all())
    grid_rows = []
    display_days = list(TimetableEntry.Weekday.choices[:5])
    if version:
        weekend_days = {entry.weekday for entry in entries if entry.weekday > 4}
        display_days += [day for day in TimetableEntry.Weekday.choices if day[0] in weekend_days]
        entry_by_slot = {(entry.weekday, entry.period_id): entry for entry in entries}
        for period in periods:
            grid_rows.append({
                'period': period,
                'cells': [
                    {'day': day, 'entry': entry_by_slot.get((day[0], period.pk))}
                    for day in display_days
                ],
            })
    return render(request, 'school/student_timetable.html', {
        'student': student,
        'enrollment': enrollment,
        'version': version,
        'entries': entries,
        'periods': periods,
        'grid_rows': grid_rows,
        'days': display_days,
    })
