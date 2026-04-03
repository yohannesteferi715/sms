from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile

from openpyxl import Workbook

from .models import (
    Announcement,
    AssessmentType,
    Assignment,
    ClassSection,
    Enrollment,
    Grade,
    GradeFeedbackNotification,
    Student,
    Subject,
    TeacherProfile,
)

User = get_user_model()


class PublicAndAuthTests(TestCase):
    def test_login_page_renders(self):
        response = self.client.get(reverse('school:login'))
        self.assertEqual(response.status_code, 200)

    def test_root_redirects_anonymous_to_login(self):
        response = self.client.get(reverse('school:dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('school:login'), response.url)


class AnnouncementAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='testadmin',
            password='x',
            role=User.Role.ADMIN,
            is_staff=True,
        )
        cls.student_user = User.objects.create_user(
            username='teststudent',
            password='x',
            role=User.Role.STUDENT,
        )
        cls.student = Student.objects.create(
            student_id='TST001',
            first_name='Test',
            last_name='Student',
            grade_level=Student.GradeLevel.NINTH,
            user=cls.student_user,
        )
        cls.staff_post = Announcement.objects.create(
            title='Staff only',
            body='Internal',
            author=cls.admin,
            visibility=Announcement.Visibility.ALL_STAFF,
            visible_to_students=False,
        )

    def test_student_cannot_open_staff_only_announcement(self):
        self.client.force_login(self.student_user)
        url = reverse('school:announcement_detail', kwargs={'pk': self.staff_post.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_student_can_open_visible_announcement(self):
        post = Announcement.objects.create(
            title='For students',
            body='Hello',
            author=self.admin,
            visibility=Announcement.Visibility.ALL_STAFF,
            visible_to_students=True,
        )
        self.client.force_login(self.student_user)
        url = reverse('school:announcement_detail', kwargs={'pk': post.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)


class StaffStudentBoundaryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student_user = User.objects.create_user(
            username='portalstudent',
            password='x',
            role=User.Role.STUDENT,
        )
        Student.objects.create(
            student_id='BRV001',
            first_name='Boundary',
            last_name='Test',
            grade_level=Student.GradeLevel.TENTH,
            user=cls.student_user,
        )
        cls.teacher_user = User.objects.create_user(
            username='portalteacher',
            password='x',
            role=User.Role.TEACHER,
        )
        TeacherProfile.objects.create(
            user=cls.teacher_user,
            employee_id='T-BRV-1',
        )

    def test_student_redirected_from_staff_section_list(self):
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('school:section_list'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('school:my_dashboard'), response['Location'])

    def test_teacher_can_open_section_list(self):
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('school:section_list'))
        self.assertEqual(response.status_code, 200)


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


class GradePortalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher_user = User.objects.create_user(
            username='gpt',
            password='p',
            role=User.Role.TEACHER,
        )
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='T-GP')
        cls.student_user = User.objects.create_user(
            username='gps',
            password='p',
            role=User.Role.STUDENT,
        )
        cls.student = Student.objects.create(
            student_id='GP001',
            first_name='Grade',
            last_name='Portal',
            grade_level=Student.GradeLevel.NINTH,
            user=cls.student_user,
        )
        subj = Subject.objects.create(code='GP', name='Grade portal subject')
        cls.section = ClassSection.objects.create(
            subject=subj,
            teacher=cls.teacher,
            name='GP section',
            school_year='2025–2026',
        )
        cls.enrollment = Enrollment.objects.create(student=cls.student, section=cls.section)
        at, _ = AssessmentType.objects.get_or_create(name='Quiz', defaults={'sort_order': 20})
        cls.assignment = Assignment.objects.create(
            section=cls.section,
            assessment_type=at,
            title='Quiz 1',
            max_points=Decimal('100'),
            grades_published=True,
        )
        cls.grade = Grade.objects.create(
            enrollment=cls.enrollment,
            assignment=cls.assignment,
            points=Decimal('70'),
            student_acknowledgment=Grade.StudentAcknowledgment.PENDING,
        )

    def test_student_reject_creates_teacher_notification(self):
        self.client.force_login(self.student_user)
        url = reverse('school:my_grade_response', kwargs={'grade_pk': self.grade.pk})
        response = self.client.post(url, {'action': 'reject', 'student_comment': 'Please review'})
        self.assertEqual(response.status_code, 302)
        self.grade.refresh_from_db()
        self.assertEqual(self.grade.student_acknowledgment, Grade.StudentAcknowledgment.REJECTED)
        self.assertTrue(
            GradeFeedbackNotification.objects.filter(
                recipient=self.teacher_user,
                is_rejection=True,
            ).exists()
        )

    def test_teacher_excel_import_updates_points(self):
        self.client.force_login(self.teacher_user)
        buf = BytesIO()
        wb = Workbook()
        ws = wb.active
        ws.append(['student_id', 'points', 'comment'])
        ws.append(['GP001', 88, 'imported'])
        wb.save(buf)
        buf.seek(0)
        upload = SimpleUploadedFile(
            'grades.xlsx',
            buf.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        url = reverse('school:assignment_grades', kwargs={'pk': self.assignment.pk})
        response = self.client.post(url, {'excel_import': '1', 'excel_file': upload})
        self.assertEqual(response.status_code, 302)
        self.grade.refresh_from_db()
        self.assertEqual(self.grade.points, Decimal('88'))
        self.assertEqual(self.grade.comment, 'imported')
        self.assertEqual(self.grade.student_acknowledgment, Grade.StudentAcknowledgment.PENDING)
