from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from school.forms import StudentPortalAccountForm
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

    def test_non_superuser_admin_cannot_create_admin_or_see_create_button(self):
        self.client.force_login(self.school_admin)
        self.assertEqual(self.client.get(reverse('school:admin_add')).status_code, 404)
        list_response = self.client.get(reverse('school:admin_list'))
        self.assertEqual(list_response.status_code, 200)
        self.assertNotContains(list_response, reverse('school:admin_add'))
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
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(User.objects.filter(username='secondadmin').exists())

        su_reset = self.client.get(
            reverse('school:admin_set_password', kwargs={'user_pk': self.superuser.pk})
        )
        self.assertEqual(su_reset.status_code, 404)

    def test_admin_create_validation_errors(self):
        self.client.force_login(self.superuser)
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


class AuthSecurityAndLifecycleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='secadmin',
            password='SecAdminPassword!99',
            role=User.Role.ADMIN,
        )
        cls.student_user = User.objects.create_user(
            username='secstudent',
            password='SecStudentPassword!99',
            first_name='Sec',
            last_name='Student',
            role=User.Role.STUDENT,
        )
        cls.student = Student.objects.create(
            student_id='SEC-001',
            first_name='Sec',
            last_name='Student',
            grade_level=Student.GradeLevel.TENTH,
            user=cls.student_user,
        )

    def test_login_honors_safe_next_and_blocks_external_next(self):
        target = reverse('school:student_list')
        resp = self.client.post(
            f'{reverse("school:login")}?next={target}',
            {'username': 'secadmin', 'password': 'SecAdminPassword!99', 'next': target},
        )
        self.assertRedirects(resp, target)
        self.client.logout()

        bad_resp = self.client.post(
            reverse('school:login'),
            {'username': 'secadmin', 'password': 'SecAdminPassword!99', 'next': 'https://evil.example/'},
        )
        self.assertRedirects(bad_resp, reverse('school:dashboard'))

    def test_admin_set_password_sanitizes_javascript_next_url(self):
        self.client.force_login(self.admin)
        url = reverse('school:admin_set_password', kwargs={'user_pk': self.student_user.pk})
        resp = self.client.get(url, {'next': 'javascript:alert(1)'})
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'javascript:alert(1)')

    def test_admin_only_announcement_cannot_be_exposed_to_students(self):
        self.client.force_login(self.admin)
        create_resp = self.client.post(
            reverse('school:announcement_add'),
            {
                'title': 'Private Admin Note',
                'body': 'Confidential',
                'visibility': Announcement.Visibility.ADMIN_ONLY,
                'visible_to_students': 'on',
            },
        )
        self.assertEqual(create_resp.status_code, 200)
        self.assertFalse(Announcement.objects.filter(title='Private Admin Note').exists())

        forced = Announcement.objects.create(
            title='Forced Admin Only',
            body='Secret',
            author=self.admin,
            visibility=Announcement.Visibility.ADMIN_ONLY,
            visible_to_students=True,
        )
        self.client.force_login(self.student_user)
        self.assertEqual(
            self.client.get(reverse('school:announcement_detail', kwargs={'pk': forced.pk})).status_code,
            404,
        )
        dash = self.client.get(reverse('school:my_dashboard'))
        self.assertNotContains(dash, 'Forced Admin Only')

    def test_student_update_syncs_user_and_delete_removes_portal_user(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse('school:student_edit', kwargs={'pk': self.student.pk}),
            {
                'student_id': 'SEC-001',
                'first_name': 'Updated',
                'last_name': 'Learner',
                'email': 'updated@riverside.edu',
                'gender': 'F',
                'grade_level': '10',
            },
        )
        self.student_user.refresh_from_db()
        self.assertEqual(self.student_user.first_name, 'Updated')
        self.assertEqual(self.student_user.last_name, 'Learner')
        self.assertEqual(self.student_user.email, 'updated@riverside.edu')

        del_resp = self.client.post(reverse('school:student_delete', kwargs={'pk': self.student.pk}))
        self.assertRedirects(del_resp, reverse('school:student_list'))
        self.assertFalse(Student.objects.filter(pk=self.student.pk).exists())
        self.assertFalse(User.objects.filter(pk=self.student_user.pk).exists())

    def test_student_portal_form_preserves_whitespace_and_validates_password(self):
        weak_form = StudentPortalAccountForm(
            data={'username': 'stu_ws', 'password1': '123', 'password2': '123'}
        )
        self.assertFalse(weak_form.is_valid())
        padded = ' PaddedPass!99 '
        valid_form = StudentPortalAccountForm(
            data={'username': 'stu_ws', 'password1': padded, 'password2': padded}
        )
        self.assertTrue(valid_form.is_valid())
        self.assertEqual(valid_form.cleaned_data['password1'], padded)
