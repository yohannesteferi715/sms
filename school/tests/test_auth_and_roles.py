from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from school.models import Announcement, Student, TeacherProfile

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
