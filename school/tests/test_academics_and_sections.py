from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from school.models import AssessmentType, ClassSection, Student, Subject, TeacherProfile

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
        from school.attendance_summary import students_with_frequent_absences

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
