"""Thin view layer: auth, parameter parsing, service calls, template/CSV response."""

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render

from school.models import AcademicTerm, Subject

from .csv_export import analytics_dashboard_csv_response
from .parameters import (
    parse_threshold,
    resolve_term_from_get,
    selected_subject_ids_from_getlist,
)
from .services import (
    attendance_overview,
    at_risk_and_honor_lists,
    grade_distribution_bins,
    grade_gender_breakdown,
    open_incidents_by_grade,
    overall_school_stats,
    section_performance_rows,
    student_overall_averages,
    students_passing_all_subjects,
    subject_mean_scores,
    subject_pass_counts,
)


@login_required
def admin_dashboard(request):
    if not request.user.is_school_admin:
        raise Http404()

    threshold = parse_threshold(request.GET.get('threshold'), 70.0)
    honor_threshold = max(threshold, parse_threshold(request.GET.get('honor'), 85.0))
    since_days = int(parse_threshold(request.GET.get('since_days'), 30.0, 7.0, 365.0))

    term = resolve_term_from_get(request.GET)
    selected_subject_ids = selected_subject_ids_from_getlist(
        request.GET.getlist,
        is_submitted=('subjects_filtered' in request.GET),
    )

    grade_rows, gender_totals = grade_gender_breakdown()
    subject_rows = subject_pass_counts(threshold, term=term)
    pass_all_count, pass_all_eligible = students_passing_all_subjects(
        selected_subject_ids, threshold, term=term
    )
    section_rows = section_performance_rows(threshold, term=term)
    ranked_averages = student_overall_averages(term=term)
    at_risk, honor_roll = at_risk_and_honor_lists(
        threshold, honor_threshold, term=term, limit=20, ranked=ranked_averages
    )
    school_mean, school_n = overall_school_stats(term=term, ranked=ranked_averages)
    dist_bins = grade_distribution_bins(term=term, ranked=ranked_averages)
    att = attendance_overview(since_days=since_days)
    incident_rows, incident_open_total = open_incidents_by_grade()
    subject_means = subject_mean_scores(term=term)

    all_subjects = Subject.objects.order_by('code')
    all_terms = AcademicTerm.objects.all().order_by('-school_year', 'sort_order', '-starts_on')

    csv_params = request.GET.copy()
    csv_params['export'] = 'csv'

    if request.GET.get('export') == 'csv':
        return analytics_dashboard_csv_response(
            term=term,
            threshold=threshold,
            honor_threshold=honor_threshold,
            subject_rows=subject_rows,
            section_rows=section_rows,
            at_risk=at_risk,
            honor_roll=honor_roll,
            school_mean=school_mean,
            school_n=school_n,
            att=att,
            pass_all_count=pass_all_count,
            pass_all_eligible=pass_all_eligible,
            grade_rows=grade_rows,
            gender_totals=gender_totals,
            subject_means=subject_means,
            dist_bins=dist_bins,
            incident_rows=incident_rows,
            incident_open_total=incident_open_total,
        )

    return render(
        request,
        'analytics/dashboard.html',
        {
            'threshold': threshold,
            'honor_threshold': honor_threshold,
            'since_days': since_days,
            'term': term,
            'all_terms': all_terms,
            'grade_rows': grade_rows,
            'gender_totals': gender_totals,
            'subject_rows': subject_rows,
            'subject_means': subject_means,
            'pass_all_count': pass_all_count,
            'pass_all_eligible': pass_all_eligible,
            'section_rows': section_rows,
            'at_risk': at_risk,
            'honor_roll': honor_roll,
            'school_mean': school_mean,
            'school_n': school_n,
            'dist_bins': dist_bins,
            'att': att,
            'incident_rows': incident_rows,
            'incident_open_total': incident_open_total,
            'all_subjects': all_subjects,
            'selected_subject_ids': set(selected_subject_ids),
            'csv_export_query': csv_params.urlencode(),
        },
    )


@login_required
def annual_attendance_dashboard(request):
    from school.views.annual_attendance import admin_attendance_analytics

    return admin_attendance_analytics(request)
