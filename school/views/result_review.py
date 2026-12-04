from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from ..annual_results import annual_result
from ..models import AnnualEnrollment, StudentSemesterReview
from .access import require_portal_student


@login_required
def student_result_review(request):
    student, response = require_portal_student(request)
    if response is not None:
        return response
    enrollments = AnnualEnrollment.objects.filter(student=student).select_related('academic_class').order_by('-academic_class__school_year')
    enrollment_id = request.GET.get('enrollment') or request.POST.get('enrollment')
    enrollment = enrollments.filter(pk=enrollment_id).first() if enrollment_id else enrollments.first()
    if not enrollment:
        return render(request, 'school/student_result_review.html', {'student': student, 'enrollments': enrollments})

    calculated = annual_result(enrollment, finalized_only=True)
    review_rows = []
    for subject in calculated['rows']:
        for semester in subject['semesters']:
            if semester['total'] is None:
                continue
            review, _ = StudentSemesterReview.objects.get_or_create(
                enrollment=enrollment,
                class_subject=subject['class_subject'],
                term=semester['term'],
            )
            review_rows.append({'review': review, 'subject': subject['class_subject'].subject, 'semester': semester})

    if request.method == 'POST':
        if request.POST.get('action') != 'review':
            raise Http404()
        review = get_object_or_404(StudentSemesterReview, pk=request.POST.get('review'), enrollment=enrollment)
        action = request.POST.get('decision')
        note = request.POST.get('note', '').strip()
        if action not in ('accept', 'correction'):
            raise Http404()
        if action == 'correction' and not note:
            messages.error(request, 'Add a short note describing the correction you need.')
        else:
            review.status = StudentSemesterReview.Status.ACCEPTED if action == 'accept' else StudentSemesterReview.Status.CORRECTION
            review.student_note = note if action == 'correction' else ''
            review.reviewed_at = timezone.now()
            review.save(update_fields=['status', 'student_note', 'reviewed_at'])
            messages.success(request, 'Your result response has been recorded.')
        return redirect(f"{request.path}?enrollment={enrollment.pk}")

    return render(request, 'school/student_result_review.html', {
        'student': student, 'enrollments': enrollments, 'selected_enrollment': enrollment,
        'review_rows': review_rows,
    })
