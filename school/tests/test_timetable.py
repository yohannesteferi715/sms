from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from school.models import (
    AcademicClass,
    AnnualEnrollment,
    ClassSubject,
    Student,
    Subject,
    TeacherProfile,
    TimetableSlot,
    User,
)

User = get_user_model()


class TimetableSlotTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='tt_admin', password='strong-password', role=User.Role.ADMIN, is_staff=True
        )
        cls.teacher_user = User.objects.create_user(
            username='tt_teacher', password='strong-password', role=User.Role.TEACHER
        )
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='TT-01')
        cls.other_teacher_user = User.objects.create_user(
            username='tt_teacher2', password='strong-password', role=User.Role.TEACHER
        )
        cls.other_teacher = TeacherProfile.objects.create(user=cls.other_teacher_user, employee_id='TT-02')
        cls.student_user = User.objects.create_user(
            username='tt_student', password='strong-password', role=User.Role.STUDENT
        )
        cls.student = Student.objects.create(
            student_id='TT-STU-1', first_name='Sam', last_name='Student',
            grade_level=Student.GradeLevel.EIGHTH, user=cls.student_user,
        )
        cls.class_a = AcademicClass.objects.create(school_year='2026-2027', grade_level=8, section_code='A')
        cls.class_b = AcademicClass.objects.create(school_year='2026-2027', grade_level=8, section_code='B')
        cls.subject = Subject.objects.create(code='TTBIO', name='Biology')
        cls.offering_a = ClassSubject.objects.create(
            academic_class=cls.class_a, subject=cls.subject, teacher=cls.teacher
        )
        cls.offering_b = ClassSubject.objects.create(
            academic_class=cls.class_b, subject=cls.subject, teacher=cls.other_teacher
        )
        cls.enrollment = AnnualEnrollment.objects.create(
            student=cls.student, academic_class=cls.class_a, status=AnnualEnrollment.Status.ACTIVE
        )

    def test_admin_only_access(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('school:admin_timetable')).status_code, 200)
        self.assertEqual(
            self.client.get(reverse('school:class_timetable', args=[self.class_a.pk])).status_code, 200
        )
        self.client.force_login(self.teacher_user)
        self.assertEqual(self.client.get(reverse('school:admin_timetable')).status_code, 404)
        self.assertEqual(
            self.client.get(reverse('school:class_timetable', args=[self.class_a.pk])).status_code, 404
        )

    def test_admin_adds_slot_and_sees_it_on_grid(self):
        self.client.force_login(self.admin)
        url = reverse('school:class_timetable', args=[self.class_a.pk])
        response = self.client.post(
            url,
            {
                'action': 'add_slot',
                'weekday': TimetableSlot.Weekday.MONDAY,
                'period_number': 1,
                'kind': TimetableSlot.Kind.TEACHING,
                'class_subject': self.offering_a.pk,
                'room': 'A-12',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.class_a.timetable_slots.count(), 1)
        slot = self.class_a.timetable_slots.get()
        self.assertEqual(slot.room, 'A-12')

        grid = self.client.get(url)
        self.assertContains(grid, 'Biology')
        self.assertContains(grid, 'A-12')

    def test_admin_adds_free_period_without_subject(self):
        self.client.force_login(self.admin)
        url = reverse('school:class_timetable', args=[self.class_a.pk])
        response = self.client.post(
            url,
            {
                'action': 'add_slot',
                'weekday': TimetableSlot.Weekday.WEDNESDAY,
                'period_number': 2,
                'kind': TimetableSlot.Kind.FREE,
                'class_subject': '',
                'room': '',
            },
        )
        self.assertEqual(response.status_code, 302)
        slot = self.class_a.timetable_slots.get()
        self.assertIsNone(slot.class_subject_id)

    def test_teacher_and_student_see_their_timetable(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse('school:class_timetable', args=[self.class_a.pk]),
            {
                'action': 'add_slot',
                'weekday': TimetableSlot.Weekday.MONDAY,
                'period_number': 1,
                'kind': TimetableSlot.Kind.TEACHING,
                'class_subject': self.offering_a.pk,
                'room': 'A-12',
            },
        )

        self.client.force_login(self.teacher_user)
        page = self.client.get(reverse('school:teacher_timetable'))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'Biology')
        self.assertContains(page, 'Grade 8 · A')

        # Other teacher should not see this class's slot
        self.client.force_login(self.other_teacher_user)
        other_page = self.client.get(reverse('school:teacher_timetable'))
        self.assertNotContains(other_page, 'Biology')

        self.client.force_login(self.student_user)
        student_page = self.client.get(reverse('school:student_timetable'))
        self.assertEqual(student_page.status_code, 200)
        self.assertContains(student_page, 'Grade 8 · A')
        self.assertContains(student_page, 'Biology')
        self.assertContains(student_page, 'A-12')

    def test_student_without_enrolled_class_sees_empty_timetable(self):
        other_student = Student.objects.create(
            student_id='TT-STU-2', first_name='No', last_name='Class',
            grade_level=Student.GradeLevel.EIGHTH,
        )
        other_user = User.objects.create_user(
            username='tt_noclass', password='strong-password', role=User.Role.STUDENT
        )
        other_student.user = other_user
        other_student.save()
        self.client.force_login(other_user)
        response = self.client.get(reverse('school:student_timetable'))
        self.assertEqual(response.status_code, 200)

    def test_slot_edit_and_delete(self):
        self.client.force_login(self.admin)
        TimetableSlot.objects.create(
            academic_class=self.class_a, weekday=0, period_number=2,
            class_subject=self.offering_a,
        )
        slot = self.class_a.timetable_slots.get()
        url = reverse('school:class_timetable', args=[self.class_a.pk])

        self.client.post(
            f'{url}?edit={slot.pk}',
            {
                'action': 'update_slot',
                'weekday': TimetableSlot.Weekday.TUESDAY,
                'period_number': 3,
                'kind': TimetableSlot.Kind.TEACHING,
                'class_subject': self.offering_a.pk,
                'room': 'B-01',
            },
        )
        slot.refresh_from_db()
        self.assertEqual(slot.weekday, TimetableSlot.Weekday.TUESDAY)
        self.assertEqual(slot.period_number, 3)
        self.assertEqual(slot.room, 'B-01')

        self.client.post(f'{url}?edit={slot.pk}', {'action': 'delete_slot'})
        self.assertEqual(self.class_a.timetable_slots.count(), 0)

    def test_teacher_cannot_teach_two_classes_same_period(self):
        self.client.force_login(self.admin)
        url_a = reverse('school:class_timetable', args=[self.class_a.pk])
        url_b = reverse('school:class_timetable', args=[self.class_b.pk])

        # Class A gets the same teacher on Monday period 1
        self.client.post(
            url_a,
            {
                'action': 'add_slot',
                'weekday': TimetableSlot.Weekday.MONDAY,
                'period_number': 1,
                'kind': TimetableSlot.Kind.TEACHING,
                'class_subject': self.offering_a.pk,
                'room': 'A-12',
            },
        )
        self.assertEqual(self.class_a.timetable_slots.count(), 1)

        # Give class B a class subject with the SAME teacher as class A's offering
        shared_subject = Subject.objects.create(code='SHARED', name='Shared Subject')
        shared_offering = ClassSubject.objects.create(
            academic_class=self.class_b,
            subject=shared_subject,
            teacher=self.teacher,
        )

        # Class B tries to use that same teacher on Monday period 1
        response = self.client.post(
            url_b,
            {
                'action': 'add_slot',
                'weekday': TimetableSlot.Weekday.MONDAY,
                'period_number': 1,
                'kind': TimetableSlot.Kind.TEACHING,
                'class_subject': shared_offering.pk,
                'room': 'B-12',
            },
        )
        self.assertEqual(response.status_code, 200)  # form re-rendered with error
        form = response.context['form']
        self.assertFalse(form.is_valid())
        self.assertIn(
            'already teaching',
            ' '.join(form.non_field_errors()),
        )
        self.assertEqual(self.class_b.timetable_slots.count(), 0)
