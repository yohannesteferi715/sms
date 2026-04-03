"""Build CSV downloads for the analytics dashboard."""

import csv

from django.http import HttpResponse


def analytics_dashboard_csv_response(
    *,
    term,
    threshold,
    honor_threshold,
    subject_rows,
    section_rows,
    at_risk,
    honor_roll,
    school_mean,
    school_n,
    att,
):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="riverside_analytics.csv"'
    response.write('\ufeff')
    w = csv.writer(response)
    w.writerow(['Riverside High — Analytics export'])
    w.writerow(['Term filter', term or 'All terms'])
    w.writerow(['Pass threshold %', threshold])
    w.writerow(['Honor threshold %', honor_threshold])
    w.writerow(['School mean overall %', school_mean if school_mean is not None else ''])
    w.writerow(['Students in mean', school_n])
    w.writerow(['Attendance good marks', att['good']])
    w.writerow(['Attendance total marks', att['total']])
    w.writerow(['Attendance %', att['pct'] if att['pct'] is not None else ''])
    w.writerow([])
    w.writerow(['Subject pass rates'])
    w.writerow(['Code', 'Name', 'Enrolled', 'Passing', 'Pass %'])
    for row in subject_rows:
        s = row['subject']
        w.writerow([s.code, s.name, row['enrolled'], row['passing'], row['pass_pct']])
    w.writerow([])
    w.writerow(['Section performance'])
    w.writerow(['Section', 'Subject', 'Year', 'Enrolled', 'Passing', 'Pass %', 'Mean %'])
    for row in section_rows:
        sec = row['section']
        w.writerow(
            [
                sec.name,
                sec.subject.code,
                sec.school_year,
                row['enrolled'],
                row['passing'],
                row['pass_pct'],
                row['mean_pct'],
            ]
        )
    w.writerow([])
    w.writerow(['At-risk (overall < threshold)'])
    w.writerow(['Student ID', 'Name', 'Overall %'])
    for st, p in at_risk:
        w.writerow([st.student_id, st.full_name, round(p, 1)])
    w.writerow([])
    w.writerow(['Honor roll (overall >= honor threshold)'])
    w.writerow(['Student ID', 'Name', 'Overall %'])
    for st, p in honor_roll:
        w.writerow([st.student_id, st.full_name, round(p, 1)])
    return response
