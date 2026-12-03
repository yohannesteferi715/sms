from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from analytics.services import (
    at_risk_and_honor_lists,
    attendance_overview,
    section_performance_rows,
    students_passing_all_subjects,
    subject_pass_counts,
)
from school.models import (
    AcademicTerm,
    AssessmentType,
    Assignment,
    AttendanceRecord,
    ClassSection,
    Enrollment,
    Grade,
    Student,
    Subject,
    TeacherProfile,
)

User = get_user_model()


class AnalyticsDashboardAndServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='an_admin',
            password='AnAdminPassword!99',
            role=User.Role.ADMIN,
            is_staff=False,
            is_superuser=False,
        )
        cls.teacher_user = User.objects.create_user(
            username='an_teacher',
            password='AnTeacherPassword!99',
            role=User.Role.TEACHER,
        )
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='T-AN-100')
        cls.subj_math = Subject.objects.create(code='M100', name='Math 100')
        cls.subj_eng = Subject.objects.create(code='E100', name='English 100')

        cls.term_2025 = AcademicTerm.objects.create(
            name='Fall',
            school_year='2025–2026',
            starts_on=date(2025, 9, 1),
            ends_on=date(2025, 12, 20),
            is_current=True,
        )
        cls.sec_math_2025 = ClassSection.objects.create(
            subject=cls.subj_math,
            teacher=cls.teacher,
            name='Math 2025',
            school_year='2025–2026',
        )
        cls.sec_eng_2024 = ClassSection.objects.create(
            subject=cls.subj_eng,
            teacher=cls.teacher,
            name='Eng 2024',
            school_year='2024–2025',
        )

        cls.s1 = Student.objects.create(
            student_id='AN-1',
            first_name='High',
            last_name='Scorer',
            grade_level=Student.GradeLevel.TENTH,
        )
        cls.s2 = Student.objects.create(
            student_id='AN-2',
            first_name='Ungraded',
            last_name='Student',
            grade_level=Student.GradeLevel.TENTH,
        )

        cls.en_s1_math = Enrollment.objects.create(student=cls.s1, section=cls.sec_math_2025)
        cls.en_s2_math = Enrollment.objects.create(student=cls.s2, section=cls.sec_math_2025)
        cls.en_s1_eng_old = Enrollment.objects.create(student=cls.s1, section=cls.sec_eng_2024)

        atype, _ = AssessmentType.objects.get_or_create(name='Test', defaults={'sort_order': 10})
        asg = Assignment.objects.create(
            section=cls.sec_math_2025,
            assessment_type=atype,
            term=cls.term_2025,
            title='Unit 1',
            max_points=Decimal('100'),
        )
        Grade.objects.create(enrollment=cls.en_s1_math, assignment=asg, points=Decimal('85'))

    def test_non_superuser_admin_can_access_analytics_and_invalid_term_safe(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('analytics:dashboard'), {'term': 'abc'})
        self.assertEqual(resp.status_code, 200)

    def test_csv_export_query_preserves_multiple_subjects_and_exports_sections(self):
        self.client.force_login(self.admin)
        resp = self.client.get(
            reverse('analytics:dashboard'),
            {'subject': [str(self.subj_math.pk), str(self.subj_eng.pk)]},
        )
        self.assertEqual(resp.status_code, 200)
        q = resp.context['csv_export_query']
        self.assertIn(f'subject={self.subj_math.pk}', q)
        self.assertIn(f'subject={self.subj_eng.pk}', q)

        csv_resp = self.client.get(reverse('analytics:dashboard'), {'export': 'csv'})
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn(b'Subject mean scores', csv_resp.content)
        self.assertIn(b'Pass all selected subjects', csv_resp.content)

    def test_unchecking_all_subjects_does_not_reselect_all(self):
        self.client.force_login(self.admin)
        resp = self.client.get(
            reverse('analytics:dashboard'),
            {'subjects_filtered': '1'},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['selected_subject_ids'], set())
        self.assertEqual(resp.context['pass_all_count'], 0)
        self.assertEqual(resp.context['pass_all_eligible'], 0)

    def test_pass_rate_denominators_and_term_scoping(self):
        sec_rows = section_performance_rows(70.0, term=self.term_2025)
        self.assertEqual(len(sec_rows), 1)
        self.assertEqual(sec_rows[0]['section'], self.sec_math_2025)
        self.assertEqual(sec_rows[0]['enrolled'], 2)
        self.assertEqual(sec_rows[0]['graded_count'], 1)
        self.assertEqual(sec_rows[0]['passing'], 1)
        self.assertEqual(sec_rows[0]['pass_pct'], 100.0)

        subj_rows = {r['subject'].pk: r for r in subject_pass_counts(70.0, term=self.term_2025)}
        self.assertEqual(subj_rows[self.subj_math.pk]['pass_pct'], 100.0)
        self.assertEqual(subj_rows[self.subj_eng.pk]['enrolled'], 0)
        self.assertIsNone(subj_rows[self.subj_eng.pk]['pass_pct'])

    def test_stale_subject_id_does_not_zero_out_valid_subjects(self):
        passing, eligible = students_passing_all_subjects([self.subj_math.pk, 999999], 70.0)
        self.assertEqual((passing, eligible), (1, 1))

    def test_at_risk_and_honor_roll_never_overlap(self):
        at_risk, honor = at_risk_and_honor_lists(90.0, 80.0, term=self.term_2025)
        self.assertEqual(len(at_risk), 1)
        self.assertEqual(honor, [])

    def test_attendance_overview_ignores_future_dates(self):
        AttendanceRecord.objects.create(
            enrollment=self.en_s1_math,
            date=date.today() + timedelta(days=3),
            status=AttendanceRecord.Status.ABSENT,
        )
        att = attendance_overview(since_days=30)
        self.assertEqual(att['total'], 0)
        self.assertIsNone(att['pct'])
