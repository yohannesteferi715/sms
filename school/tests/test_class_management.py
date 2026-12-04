from datetime import time

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from school.models import (
    AcademicClass,
    AnnualEnrollment,
    ClassSubject,
    SchoolPeriod,
    Student,
    Subject,
    TeacherProfile,
    TimetableEntry,
    TimetableVersion,
    User,
)


class DynamicClassManagementWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='class_admin', password='AdminSecure!328', role=User.Role.ADMIN
        )
        cls.teacher_user = User.objects.create_user(
            username='class_teacher', password='TeacherSecure!328', role=User.Role.TEACHER
        )
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='CM-01')
        cls.subject = Subject.objects.create(code='CMATH', name='Mathematics')

    def test_admin_can_create_custom_class_assign_subject_register_student_and_publish_timetable(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('school:academic_class_add'),
            {
                'school_year': '2026-2027',
                'grade_level': '3',
                'section_code': 'Blue Group',
                'max_students': '30',
                'is_active': 'on',
            },
        )
        academic_class = AcademicClass.objects.get(school_year='2026-2027', grade_level=3)
        self.assertRedirects(response, reverse('school:academic_class_detail', args=[academic_class.pk]))
        self.assertEqual(academic_class.section_code, 'Blue Group')

        detail = self.client.get(reverse('school:academic_class_detail', args=[academic_class.pk]))
        self.assertEqual(detail.status_code, 200)
        for tab in ('overview', 'students', 'subjects', 'teachers', 'timetable', 'assessments', 'results'):
            self.assertContains(detail, f'?tab={tab}')

        response = self.client.post(
            f"{reverse('school:class_subject_add')}?academic_class={academic_class.pk}",
            {
                'academic_class': academic_class.pk,
                'subject': self.subject.pk,
                'teacher': self.teacher.pk,
            },
        )
        offering = ClassSubject.objects.get(academic_class=academic_class, subject=self.subject)
        self.assertRedirects(response, reverse('school:academic_class_detail', args=[academic_class.pk]))
        self.assertEqual(offering.teacher_id, self.teacher.pk)

        response = self.client.post(
            reverse('school:student_add'),
            {
                'student_id': 'CM-STD-01',
                'first_name': 'Mimi',
                'last_name': 'Student',
                'gender': 'F',
                'grade_level': '3',
                'academic_class': academic_class.pk,
                'portal_username': 'class_student',
                'password1': 'Secure!Student_9347',
                'password2': 'Secure!Student_9347',
            },
        )
        self.assertRedirects(response, reverse('school:student_list'))
        enrollment = AnnualEnrollment.objects.get(student__student_id='CM-STD-01')
        self.assertEqual(enrollment.academic_class_id, academic_class.pk)
        student_user = enrollment.student.user
        for tab in ('students', 'subjects', 'teachers', 'assessments', 'results'):
            tab_response = self.client.get(
                reverse('school:academic_class_detail', args=[academic_class.pk]), {'tab': tab}
            )
            self.assertEqual(tab_response.status_code, 200, f'Class tab failed to render: {tab}')
        self.assertContains(
            self.client.get(reverse('school:academic_class_detail', args=[academic_class.pk]), {'tab': 'students'}),
            'CM-STD-01',
        )

        SchoolPeriod.objects.create(
            name='Period 1', starts_at=time(8, 0), ends_at=time(8, 40),
            kind=SchoolPeriod.Kind.TEACHING, display_order=1,
        )
        class_url = reverse('school:class_timetable', args=[academic_class.pk])
        response = self.client.post(
            class_url,
            {'action': 'create_draft', 'effective_from': timezone.localdate().isoformat()},
        )
        version = TimetableVersion.objects.get(academic_class=academic_class, state=TimetableVersion.State.DRAFT)
        period = version.periods.get()
        response = self.client.post(
            class_url,
            {
                'action': 'add_entry',
                'version_id': version.pk,
                'weekday': TimetableEntry.Weekday.MONDAY,
                'period': period.pk,
                'class_subject': offering.pk,
                'room': 'Room 3A',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(version.entries.count(), 1)
        response = self.client.post(class_url, {'action': 'publish', 'version_id': version.pk})
        self.assertEqual(response.status_code, 302)
        version.refresh_from_db()
        self.assertEqual(version.state, TimetableVersion.State.PUBLISHED)

        self.client.force_login(student_user)
        student_timetable = self.client.get(reverse('school:student_timetable'))
        self.assertContains(student_timetable, 'Grade 3 · Blue Group')
        self.assertContains(student_timetable, 'Mathematics')
        self.assertContains(student_timetable, 'Room 3A')

        self.client.force_login(self.teacher_user)
        teacher_timetable = self.client.get(reverse('school:teacher_timetable'))
        self.assertContains(teacher_timetable, 'Blue Group')
        self.assertContains(teacher_timetable, 'Mathematics')

    def test_custom_section_names_are_unique_case_insensitively_within_grade_and_year(self):
        academic_class = AcademicClass.objects.create(
            school_year='2026-2027', grade_level=3, section_code='Blue Group'
        )
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('school:academic_class_add'),
            {
                'school_year': '2026-2027',
                'grade_level': '3',
                'section_code': 'blue group',
                'max_students': '30',
                'is_active': 'on',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'already exists')
        self.assertEqual(AcademicClass.objects.filter(school_year='2026-2027', grade_level=3).count(), 1)

    def test_section_transfer_preserves_the_previous_enrollment(self):
        source = AcademicClass.objects.create(school_year='2026-2027', grade_level=3, section_code='A')
        destination = AcademicClass.objects.create(school_year='2026-2027', grade_level=3, section_code='B')
        student = Student.objects.create(
            student_id='CM-TRANSFER-1', first_name='Tia', last_name='Learner', grade_level=3
        )
        old_enrollment = AnnualEnrollment.objects.create(student=student, academic_class=source)
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('school:annual_enrollment_edit', args=[old_enrollment.pk]),
            {
                'student': student.pk,
                'academic_class': destination.pk,
                'status': AnnualEnrollment.Status.ACTIVE,
            },
        )
        self.assertRedirects(response, reverse('school:academic_class_detail', args=[destination.pk]))
        old_enrollment.refresh_from_db()
        self.assertEqual(old_enrollment.academic_class_id, source.pk)
        self.assertEqual(old_enrollment.status, AnnualEnrollment.Status.TRANSFERRED)
        self.assertTrue(AnnualEnrollment.objects.filter(
            student=student,
            academic_class=destination,
            status=AnnualEnrollment.Status.ACTIVE,
        ).exists())

    def test_class_workspace_is_admin_only_and_archived_classes_cannot_be_enrolled(self):
        academic_class = AcademicClass.objects.create(
            school_year='2026-2027', grade_level=3, section_code='Art Studio', is_active=False
        )
        self.client.force_login(self.teacher_user)
        self.assertEqual(self.client.get(reverse('school:academic_class_detail', args=[academic_class.pk])).status_code, 404)
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse('school:annual_enrollment_add') + f'?academic_class={academic_class.pk}'
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(AnnualEnrollment.objects.filter(academic_class=academic_class).exists())
        student = Student.objects.create(
            student_id='CM-ARCH-1', first_name='Ari', last_name='Pupil', grade_level=3
        )
        response = self.client.post(
            reverse('school:annual_enrollment_add') + f'?academic_class={academic_class.pk}',
            {'student': student.pk, 'academic_class': academic_class.pk, 'status': AnnualEnrollment.Status.ACTIVE},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'archived class')
        self.assertFalse(AnnualEnrollment.objects.filter(academic_class=academic_class).exists())

    def test_admin_portal_does_not_show_teacher_schedule_links(self):
        self.client.force_login(self.admin)
        dashboard = self.client.get(reverse('school:dashboard'))
        self.assertNotContains(dashboard, 'My Teaching Timetable')
        self.assertNotContains(dashboard, reverse('school:teacher_timetable'))
        self.assertNotContains(dashboard, reverse('school:staff_schedule'))
        self.assertRedirects(
            self.client.get(reverse('school:teacher_timetable')),
            reverse('school:admin_timetable'),
        )
        self.assertRedirects(
            self.client.get(reverse('school:staff_schedule')),
            reverse('school:admin_timetable'),
        )
