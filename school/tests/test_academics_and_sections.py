from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from school.academic import attendance_rate_for_sections
from school.attendance_summary import students_with_frequent_absences
from school.forms import AcademicTermForm, AssignmentForm, ClassSectionForm, DisciplineRecordForm
from school.models import (
    AcademicTerm,
    AssessmentType,
    Assignment,
    AttendanceRecord,
    ClassSection,
    Enrollment,
    Student,
    StudentGroup,
    StudentGroupType,
    Subject,
    TeacherProfile,
)

User = get_user_model()


class AnalyticsAndAdminPasswordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='analyticsadmin',
            password='adminpass',
            role=User.Role.ADMIN,
            is_staff=True,
        )
        cls.teacher_user = User.objects.create_user(
            username='analyticsteacher',
            password='oldteacherpass',
            role=User.Role.TEACHER,
        )
        TeacherProfile.objects.create(user=cls.teacher_user, employee_id='T-AN-1')

    def test_teacher_cannot_open_analytics(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('analytics:dashboard'))
        self.assertEqual(response.status_code, 404)

    def test_admin_can_open_analytics(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('analytics:dashboard'))
        self.assertEqual(response.status_code, 200)

    def test_admin_can_set_user_password(self):
        self.client.force_login(self.admin)
        url = reverse('school:admin_set_password', kwargs={'user_pk': self.teacher_user.pk})
        response = self.client.post(
            url,
            {'password1': 'newteacherpass', 'password2': 'newteacherpass'},
        )
        self.assertEqual(response.status_code, 302)
        self.teacher_user.refresh_from_db()
        self.assertTrue(self.teacher_user.check_password('newteacherpass'))

    def test_admin_analytics_csv_export(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('analytics:dashboard'), {'export': 'csv'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertIn(b'Subject pass rates', response.content)

    def test_admin_analytics_with_term_param_renders(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('analytics:dashboard'), {'threshold': '65', 'honor': '90'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Analytics')

    def test_teacher_cannot_open_student_add(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('school:student_add'))
        self.assertEqual(response.status_code, 404)

    def test_teacher_cannot_open_teacher_add(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('school:teacher_add'))
        self.assertEqual(response.status_code, 404)

    def test_teacher_cannot_open_student_groups(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('school:student_group_list'))
        self.assertEqual(response.status_code, 404)

    def test_admin_can_open_student_groups_and_group_types(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('school:student_group_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('school:student_group_type_list')).status_code, 200)

    def test_admin_student_add_creates_portal_user(self):
        self.client.force_login(self.admin)
        data = {
            'student_id': 'NEW-STU-1',
            'first_name': 'New',
            'last_name': 'Student',
            'email': '',
            'gender': 'F',
            'date_of_birth': '',
            'grade_level': '9',
            'enrollment_date': '',
            'guardian_name': '',
            'guardian_phone': '',
            'address': '',
            'notes': '',
            'portal_username': 'newstuportal',
            'password1': 'secureStudentPass1',
            'password2': 'secureStudentPass1',
        }
        response = self.client.post(reverse('school:student_add'), data)
        self.assertEqual(response.status_code, 302)
        stu = Student.objects.get(student_id='NEW-STU-1')
        self.assertIsNotNone(stu.user_id)
        self.assertEqual(stu.user.username, 'newstuportal')
        self.assertTrue(stu.user.check_password('secureStudentPass1'))
        self.assertEqual(stu.user.role, User.Role.STUDENT)


class AttendanceAndAssessmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='attadmin',
            password='pass12345',
            role=User.Role.ADMIN,
            is_staff=True,
        )
        cls.teacher_user = User.objects.create_user(
            username='attteacher',
            password='pass12345',
            role=User.Role.TEACHER,
        )
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='T-ATT-99')
        subj = Subject.objects.create(code='ATT101', name='Attendance test subject')
        cls.section = ClassSection.objects.create(
            subject=subj,
            teacher=cls.teacher,
            name='Attendance test section',
            school_year='2025–2026',
        )
        AssessmentType.objects.get_or_create(name='Quiz', defaults={'sort_order': 20})

    def test_frequent_absences_empty_when_high_threshold(self):
        self.assertEqual(students_with_frequent_absences(min_absences=500), [])

    def test_teacher_can_open_attendance_for_their_section(self):
        self.client.force_login(self.teacher_user)
        url = reverse('school:section_attendance', kwargs={'pk': self.section.pk})
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_assessment_type_list(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('school:assessment_type_list')).status_code, 200)

    def test_teacher_cannot_open_assessment_types(self):
        self.client.force_login(self.teacher_user)
        self.assertEqual(self.client.get(reverse('school:assessment_type_list')).status_code, 404)


class DomainValidationAndAttendanceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='domadmin',
            password='DomAdminPassword!99',
            role=User.Role.ADMIN,
        )
        cls.teacher_user = User.objects.create_user(
            username='domteacher',
            password='DomTeacherPassword!99',
            role=User.Role.TEACHER,
        )
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='T-DOM-1')
        cls.subj1 = Subject.objects.create(code='DOM101', name='Domain Math')
        cls.subj2 = Subject.objects.create(code='DOM102', name='Domain Science')
        cls.section = ClassSection.objects.create(
            subject=cls.subj1,
            teacher=cls.teacher,
            name='DOM Section 1',
            school_year='2025–2026',
            period=2,
            max_students=1,
        )
        cls.other_section = ClassSection.objects.create(
            subject=cls.subj2,
            teacher=cls.teacher,
            name='DOM Section 2',
            school_year='2025–2026',
            period=4,
            max_students=5,
        )
        cls.student1 = Student.objects.create(
            student_id='DOM-S1',
            first_name='Alice',
            last_name='First',
            grade_level=Student.GradeLevel.NINTH,
        )
        cls.student2 = Student.objects.create(
            student_id='DOM-S2',
            first_name='Bob',
            last_name='Second',
            grade_level=Student.GradeLevel.NINTH,
        )
        cls.enrollment1 = Enrollment.objects.create(student=cls.student1, section=cls.section)
        cls.atype, _ = AssessmentType.objects.get_or_create(name='Exam', defaults={'sort_order': 30})
        cls.assignment = Assignment.objects.create(
            section=cls.section,
            assessment_type=cls.atype,
            title='Midterm',
            max_points=100,
        )
        cls.group_type = StudentGroupType.objects.create(name='Honor Society')
        cls.group = StudentGroup.objects.create(
            name='Mathletes',
            group_type=cls.group_type,
            school_year='2025–2026',
        )

    def test_invalid_term_query_param_does_not_500(self):
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse('school:section_detail', kwargs={'pk': self.section.pk}), {'term': 'abc'}).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                reverse('school:student_transcript', kwargs={'pk': self.student1.pk}), {'term': 'abc'}
            ).status_code,
            200,
        )

    def test_protected_delete_shows_error_instead_of_500(self):
        self.client.force_login(self.admin)
        r1 = self.client.post(reverse('school:assessment_type_delete', kwargs={'pk': self.atype.pk}))
        self.assertRedirects(r1, reverse('school:assessment_type_list'))
        self.assertTrue(AssessmentType.objects.filter(pk=self.atype.pk).exists())

        r2 = self.client.post(reverse('school:student_group_type_delete', kwargs={'pk': self.group_type.pk}))
        self.assertRedirects(r2, reverse('school:student_group_type_list'))
        self.assertTrue(StudentGroupType.objects.filter(pk=self.group_type.pk).exists())

    def test_section_capacity_enforced_and_invalid_enroll_keeps_context(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse('school:section_enroll', kwargs={'pk': self.section.pk}),
            {'student': self.student2.pk},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'maximum capacity')
        self.assertIn('terms_for_year', resp.context)
        self.assertIn('at_risk', resp.context)
        self.assertFalse(Enrollment.objects.filter(student=self.student2, section=self.section).exists())

    def test_section_period_conflict_and_capacity_floor(self):
        form = ClassSectionForm(
            data={
                'subject': self.subj2.pk,
                'teacher': self.teacher.pk,
                'name': 'Conflict class',
                'homeroom_section': '',
                'room': '101',
                'period': 2,
                'school_year': '2025–2026',
                'max_students': 20,
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn('period', form.errors)

        zero_cap = ClassSectionForm(
            data={
                'subject': self.subj2.pk,
                'teacher': self.teacher.pk,
                'name': 'Zero cap class',
                'homeroom_section': '',
                'room': '102',
                'period': 6,
                'school_year': '2025–2026',
                'max_students': 0,
            }
        )
        self.assertFalse(zero_cap.is_valid())
        self.assertIn('max_students', zero_cap.errors)

    def test_term_dates_assignment_validation_and_discipline_enrollment(self):
        bad_term = AcademicTermForm(
            data={
                'name': 'Backwards',
                'school_year': '2025–2026',
                'starts_on': '2026-06-01',
                'ends_on': '2026-01-01',
                'sort_order': 1,
            }
        )
        self.assertFalse(bad_term.is_valid())
        self.assertIn('ends_on', bad_term.errors)

        old_term = AcademicTerm.objects.create(
            name='Fall old',
            school_year='2024–2025',
            starts_on=date(2024, 9, 1),
            ends_on=date(2024, 12, 20),
        )
        bad_asg = AssignmentForm(
            data={
                'title': 'Wrong term year',
                'description': '',
                'assessment_type': self.atype.pk,
                'term': old_term.pk,
                'max_points': '0',
                'due_date': '',
            },
            section=self.section,
        )
        self.assertFalse(bad_asg.is_valid())
        self.assertIn('max_points', bad_asg.errors)
        self.assertIn('term', bad_asg.errors)

        bad_inc = DisciplineRecordForm(
            data={
                'student': self.student1.pk,
                'related_section': self.other_section.pk,
                'occurred_on': date.today().isoformat(),
                'category': 'conduct',
                'severity': 'low',
                'title': 'Not enrolled',
                'narrative': 'Test',
                'action_taken': '',
            }
        )
        self.assertFalse(bad_inc.is_valid())
        self.assertIn('related_section', bad_inc.errors)

    def test_attendance_rejects_future_date_and_mark_all_preserves_notes(self):
        self.client.force_login(self.teacher_user)
        today = date.today()
        tomorrow = today + timedelta(days=1)
        url = reverse('school:section_attendance', kwargs={'pk': self.section.pk})

        # Future date POST rejected
        fut_resp = self.client.post(
            f'{url}?date={tomorrow.isoformat()}',
            {f'status_{self.enrollment1.pk}': AttendanceRecord.Status.ABSENT},
        )
        self.assertEqual(fut_resp.status_code, 302)
        self.assertFalse(
            AttendanceRecord.objects.filter(enrollment=self.enrollment1, date=tomorrow).exists()
        )

        # Existing note preserved on mark_all
        AttendanceRecord.objects.create(
            enrollment=self.enrollment1,
            date=today,
            status=AttendanceRecord.Status.TARDY,
            note='Bus delay',
            recorded_by=self.teacher_user,
        )
        self.client.post(f'{url}?date={today.isoformat()}', {'mark_all': AttendanceRecord.Status.PRESENT})
        rec = AttendanceRecord.objects.get(enrollment=self.enrollment1, date=today)
        self.assertEqual(rec.status, AttendanceRecord.Status.PRESENT)
        self.assertEqual(rec.note, 'Bus delay')

    def test_attendance_aggregates_exclude_future_records(self):
        future_day = date.today() + timedelta(days=5)
        for offset in range(1, 5):
            AttendanceRecord.objects.create(
                enrollment=self.enrollment1,
                date=future_day + timedelta(days=offset),
                status=AttendanceRecord.Status.ABSENT,
            )
        good, total = attendance_rate_for_sections(
            ClassSection.objects.filter(pk=self.section.pk),
            date.today() - timedelta(days=7),
        )
        self.assertEqual((good, total), (0, 0))
        self.assertEqual(students_with_frequent_absences(min_absences=4), [])

    def test_grades_1_to_12_and_setup_two_semesters(self):
        from analytics.services import grade_gender_breakdown

        levels = [lvl for lvl, _lbl in Student.GradeLevel.choices]
        self.assertEqual(levels, list(range(1, 13)))

        rows, _totals = grade_gender_breakdown()
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[0]['label'], 'Grade 1')
        self.assertEqual(rows[-1]['label'], 'Grade 12')

        self.client.force_login(self.teacher_user)
        t_resp = self.client.post(
            reverse('school:term_setup_semesters'),
            {'school_year': '2026–2027'},
        )
        self.assertEqual(t_resp.status_code, 404)

        self.client.force_login(self.admin)
        a_resp = self.client.post(
            reverse('school:term_setup_semesters'),
            {'school_year': '2026–2027'},
        )
        self.assertRedirects(a_resp, reverse('school:term_list'))
        terms = list(
            AcademicTerm.objects.filter(school_year='2026–2027').order_by('sort_order')
        )
        self.assertEqual([t.name for t in terms], ['1st Semester', '2nd Semester'])
        self.assertTrue(terms[0].is_current)
        self.assertFalse(terms[1].is_current)

        # Idempotent second call does not duplicate or error
        self.client.post(reverse('school:term_setup_semesters'), {'school_year': '2026–2027'})
        self.assertEqual(AcademicTerm.objects.filter(school_year='2026–2027').count(), 2)

        # Grade 1 student creation succeeds
        resp = self.client.post(
            reverse('school:student_add'),
            {
                'student_id': 'G1-001',
                'first_name': 'Abebe',
                'last_name': 'Kebede',
                'email': '',
                'gender': 'M',
                'date_of_birth': '',
                'grade_level': '1',
                'enrollment_date': '',
                'guardian_name': '',
                'guardian_phone': '',
                'address': '',
                'notes': '',
                'portal_username': 'abebe_g1',
                'password1': 'GradeOnePass!99',
                'password2': 'GradeOnePass!99',
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Student.objects.get(student_id='G1-001').grade_level, Student.GradeLevel.FIRST)
