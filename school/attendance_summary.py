"""Aggregated attendance metrics for dashboards (no view-layer coupling)."""

from datetime import date, timedelta

from django.db.models import Count, Q

from .models import AttendanceRecord, Student


def students_with_frequent_absences(
    *,
    since_days: int = 30,
    min_absences: int = 4,
    limit: int = 20,
):
    """
    Students with at least ``min_absences`` absent marks since ``since_days`` ago.
    Each absent mark in any class counts (teachers take attendance per section).
    """
    today = date.today()
    since = today - timedelta(days=since_days)
    absent = AttendanceRecord.Status.ABSENT
    qs = (
        Student.objects.annotate(
            absent_marks=Count(
                'enrollments__attendance',
                filter=Q(
                    enrollments__attendance__date__gte=since,
                    enrollments__attendance__date__lte=today,
                    enrollments__attendance__status=absent,
                ),
            )
        )
        .filter(absent_marks__gte=min_absences)
        .order_by('-absent_marks', 'last_name', 'first_name')[:limit]
    )
    return [{'student': s, 'absent_count': s.absent_marks} for s in qs]
