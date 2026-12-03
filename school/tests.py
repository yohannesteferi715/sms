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


class AdminCreationAndStudentRegistrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_superuser(
            username='rootsuper',
            email='root@example.com',
            password='RootSuperPassword!1',
            first_name='Root',
            last_name='Super',
        )
        cls.school_admin = User.objects.create_user(
            username='plainadmin',
            password='PlainAdminPassword!1',
            first_name='Plain',
            last_name='Admin',
            role=User.Role.ADMIN,
            is_staff=False,
            is_superuser=False,
        )
        cls.teacher_user = User.objects.create_user(
            username='plainteacher',
            password='TeacherPassword!1',
            role=User.Role.TEACHER,
        )
        TeacherProfile.objects.create(user=cls.teacher_user, employee_id='T-ADM-1')
        cls.student_user = User.objects.create_user(
            username='plainstudent',
            password='StudentPassword!1',
            role=User.Role.STUDENT,
        )
        Student.objects.create(
            student_id='ADM-STU-0',
            first_name='Plain',
            last_name='Student',
            grade_level=Student.GradeLevel.NINTH,
            user=cls.student_user,
        )

    def test_anonymous_redirected_from_admin_and_student_registration(self):
        for name in ('school:admin_list', 'school:admin_add', 'school:student_add'):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse('school:login'), resp.url)

    def test_teacher_and_student_cannot_access_admin_creation_or_student_add(self):
        for account in (self.teacher_user, self.student_user):
            self.client.force_login(account)
            for name in ('school:admin_list', 'school:admin_add', 'school:student_add'):
                resp = self.client.get(reverse(name))
                self.assertEqual(resp.status_code, 404)
            self.assertEqual(
                self.client.post(
                    reverse('school:admin_add'),
                    {
                        'username': 'unauth_admin',
                        'first_name': 'Bad',
                        'last_name': 'Actor',
                        'password1': 'StrongAdminPass!99',
                        'password2': 'StrongAdminPass!99',
                    },
                ).status_code,
                404,
            )
            self.assertFalse(User.objects.filter(username='unauth_admin').exists())

    def test_superuser_can_create_non_superuser_admin(self):
        self.client.force_login(self.superuser)
        resp = self.client.post(
            reverse('school:admin_add'),
            {
                'username': 'officeadmin',
                'first_name': 'Office',
                'last_name': 'Admin',
                'email': 'office@riverside.edu',
                'password1': 'Zx9#kLm4!qPr72',
                'password2': 'Zx9#kLm4!qPr72',
            },
        )
        self.assertRedirects(resp, reverse('school:admin_list'))
        created = User.objects.get(username='officeadmin')
        self.assertEqual(created.role, User.Role.ADMIN)
        self.assertTrue(created.is_school_admin)
        self.assertFalse(created.is_superuser)
        self.assertFalse(created.is_staff)
        self.assertTrue(created.check_password('Zx9#kLm4!qPr72'))

        list_resp = self.client.get(reverse('school:admin_list'))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'officeadmin')

    def test_non_superuser_admin_can_register_student_and_manage_portal(self):
        self.client.force_login(self.school_admin)
        self.assertEqual(self.client.get(reverse('school:student_add')).status_code, 200)
        resp = self.client.post(
            reverse('school:student_add'),
            {
                'student_id': 'NONSU-100',
                'first_name': 'Maya',
                'last_name': 'Lin',
                'email': 'maya@riverside.edu',
                'gender': 'F',
                'date_of_birth': '',
                'grade_level': '10',
                'enrollment_date': '',
                'guardian_name': '',
                'guardian_phone': '',
                'address': '',
                'notes': '',
                'portal_username': 'mayalin',
                'password1': 'MayaStudentPass!99',
                'password2': 'MayaStudentPass!99',
            },
        )
        self.assertRedirects(resp, reverse('school:student_list'))
        student = Student.objects.get(student_id='NONSU-100')
        self.assertIsNotNone(student.user_id)
        self.assertEqual(student.user.role, User.Role.STUDENT)
        self.assertFalse(student.user.is_staff)
        self.assertFalse(student.user.is_superuser)
        self.assertTrue(student.user.check_password('MayaStudentPass!99'))

        portal_resp = self.client.get(
            reverse('school:student_portal_setup', kwargs={'pk': student.pk})
        )
        self.assertEqual(portal_resp.status_code, 200)
        self.assertContains(
            portal_resp,
            reverse('school:admin_set_password', kwargs={'user_pk': student.user_id}),
        )

    def test_non_superuser_admin_can_create_admin_but_not_reset_superuser(self):
        self.client.force_login(self.school_admin)
        resp = self.client.post(
            reverse('school:admin_add'),
            {
                'username': 'secondadmin',
                'first_name': 'Second',
                'last_name': 'Admin',
                'email': '',
                'password1': 'Qw8@mNp3!vBt64',
                'password2': 'Qw8@mNp3!vBt64',
            },
        )
        self.assertRedirects(resp, reverse('school:admin_list'))
        second = User.objects.get(username='secondadmin')
        self.assertEqual(second.role, User.Role.ADMIN)
        self.assertFalse(second.is_superuser)
        self.assertFalse(second.is_staff)

        su_reset = self.client.get(
            reverse('school:admin_set_password', kwargs={'user_pk': self.superuser.pk})
        )
        self.assertEqual(su_reset.status_code, 404)

    def test_admin_create_validation_errors(self):
        self.client.force_login(self.school_admin)
        # Duplicate username
        dup_resp = self.client.post(
            reverse('school:admin_add'),
            {
                'username': 'plainadmin',
                'first_name': 'Dup',
                'last_name': 'User',
                'password1': 'ValidAdminPass!99',
                'password2': 'ValidAdminPass!99',
            },
        )
        self.assertEqual(dup_resp.status_code, 200)
        self.assertContains(dup_resp, 'already taken')

        # Password mismatch
        mismatch_resp = self.client.post(
            reverse('school:admin_add'),
            {
                'username': 'mismatchadmin',
                'first_name': 'Mis',
                'last_name': 'Match',
                'password1': 'ValidAdminPass!99',
                'password2': 'DifferentPass!99',
            },
        )
        self.assertEqual(mismatch_resp.status_code, 200)
        self.assertFalse(User.objects.filter(username='mismatchadmin').exists())

        # Weak password rejected by Django password validators
        weak_resp = self.client.post(
            reverse('school:admin_add'),
            {
                'username': 'weakadmin',
                'first_name': 'Weak',
                'last_name': 'Pass',
                'password1': '123',
                'password2': '123',
            },
        )
        self.assertEqual(weak_resp.status_code, 200)
        self.assertFalse(User.objects.filter(username='weakadmin').exists())
