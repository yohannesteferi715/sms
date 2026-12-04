from datetime import time, timedelta

from django.core.exceptions import ValidationError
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
    TimetableVersionPeriod,
    User,
)


class TimetableWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user('timetable_admin', password='strong-password', role=User.Role.ADMIN)
        cls.superuser = User.objects.create_superuser('timetable_root', password='strong-password')
        cls.teacher_user = User.objects.create_user('timetable_teacher', password='strong-password')
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='TT-01')
        cls.other_teacher_user = User.objects.create_user('timetable_teacher2', password='strong-password')
        cls.other_teacher = TeacherProfile.objects.create(user=cls.other_teacher_user, employee_id='TT-02')
        cls.student_user = User.objects.create_user(
            'timetable_student', password='strong-password', role=User.Role.STUDENT
        )
        cls.student = Student.objects.create(
            student_id='TT-STU-1',
            first_name='Sam',
            last_name='Student',
            grade_level=Student.GradeLevel.EIGHTH,
            user=cls.student_user,
        )
        cls.class_a = AcademicClass.objects.create(
            school_year='2026-2027', grade_level=8, section_code='A'
        )
        cls.class_b = AcademicClass.objects.create(
            school_year='2026-2027', grade_level=8, section_code='B'
        )
        cls.subject_a = Subject.objects.create(code='TTBIO', name='Biology')
        cls.subject_b = Subject.objects.create(code='TTMATH', name='Mathematics')
        cls.offering_a = ClassSubject.objects.create(
            academic_class=cls.class_a, subject=cls.subject_a, teacher=cls.teacher
        )
        cls.offering_b = ClassSubject.objects.create(
            academic_class=cls.class_b, subject=cls.subject_b, teacher=cls.teacher
        )
        cls.class_b_other_offering = ClassSubject.objects.create(
            academic_class=cls.class_b,
            subject=Subject.objects.create(code='TTENG', name='English'),
            teacher=cls.other_teacher,
        )
        cls.enrollment = AnnualEnrollment.objects.create(student=cls.student, academic_class=cls.class_a)

    def make_version(self, academic_class, *, start=None, end=None, state=TimetableVersion.State.PUBLISHED):
        return TimetableVersion.objects.create(
            academic_class=academic_class,
            effective_from=start or timezone.localdate() - timedelta(days=2),
            effective_to=end,
            state=state,
            published_at=timezone.now() if state == TimetableVersion.State.PUBLISHED else None,
        )

    def make_period(self, version, *, start=time(8, 0), end=time(8, 40), order=1):
        return TimetableVersionPeriod.objects.create(
            version=version,
            name=f'Period {order}',
            starts_at=start,
            ends_at=end,
            kind=SchoolPeriod.Kind.TEACHING,
            display_order=order,
        )

    def make_entry(self, version, period, offering, *, day=0, room='Room 1'):
        return TimetableEntry.objects.create(
            version=version,
            weekday=day,
            period=period,
            class_subject=offering,
            room=room,
        )

    def test_schedule_rejects_teacher_and_room_conflicts_across_classes(self):
        published = self.make_version(self.class_a)
        published_period = self.make_period(published)
        self.make_entry(published, published_period, self.offering_a)

        draft = self.make_version(self.class_b, state=TimetableVersion.State.DRAFT)
        overlapping_period = self.make_period(draft, start=time(8, 20), end=time(9, 0))
        teacher_conflict = TimetableEntry(
            version=draft,
            weekday=0,
            period=overlapping_period,
            class_subject=self.offering_b,
            room='Room 2',
        )
        with self.assertRaises(ValidationError) as raised:
            teacher_conflict.full_clean()
        self.assertIn('already teaching', str(raised.exception))

        room_conflict = TimetableEntry(
            version=draft,
            weekday=0,
            period=overlapping_period,
            class_subject=self.class_b_other_offering,
            room='room 1',
        )
        with self.assertRaises(ValidationError) as raised:
            room_conflict.full_clean()
        self.assertIn('already assigned', str(raised.exception))

    def test_publish_rejects_conflicts_and_preserves_published_history(self):
        published = self.make_version(self.class_a)
        published_period = self.make_period(published)
        self.make_entry(published, published_period, self.offering_a)
        draft = self.make_version(self.class_b, state=TimetableVersion.State.DRAFT)
        draft_period = self.make_period(draft, start=time(8, 20), end=time(9, 0))
        self.make_entry(draft, draft_period, self.offering_b, room='Room 2')

        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('school:class_timetable', args=[self.class_b.pk]),
            {'action': 'publish', 'version_id': draft.pk},
        )
        self.assertRedirects(response, f"{reverse('school:class_timetable', args=[self.class_b.pk])}?version={draft.pk}")
        draft.refresh_from_db()
        published.refresh_from_db()
        self.assertEqual(draft.state, TimetableVersion.State.DRAFT)
        self.assertEqual(published.state, TimetableVersion.State.PUBLISHED)

    def test_published_entry_keeps_teacher_and_subject_snapshots(self):
        version = self.make_version(self.class_a)
        period = self.make_period(version)
        entry = self.make_entry(version, period, self.offering_a)
        self.offering_a.teacher = self.other_teacher
        self.offering_a.subject.name = 'Renamed Biology'
        self.offering_a.subject.save()
        self.offering_a.save()
        entry.refresh_from_db()
        self.assertEqual(entry.teacher_id, self.teacher.pk)
        self.assertEqual(entry.teacher_label, str(self.teacher))
        self.assertEqual(entry.subject_label, 'Biology')

    def test_class_cannot_have_overlapping_lessons(self):
        version = self.make_version(self.class_a, state=TimetableVersion.State.DRAFT)
        first_period = self.make_period(version)
        second_period = self.make_period(version, start=time(8, 20), end=time(9, 0), order=2)
        self.make_entry(version, first_period, self.offering_a)
        overlapping_entry = TimetableEntry(
            version=version,
            weekday=0,
            period=second_period,
            class_subject=self.offering_a,
        )
        with self.assertRaises(ValidationError) as raised:
            overlapping_entry.full_clean()
        self.assertIn('already has a lesson', str(raised.exception))

    def test_admin_only_timetable_controls_and_teacher_portal_scope(self):
        version = self.make_version(self.class_a)
        period = self.make_period(version)
        entry = self.make_entry(version, period, self.offering_a)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('school:admin_timetable')).status_code, 200)
        self.assertEqual(self.client.get(reverse('school:class_timetable', args=[self.class_a.pk])).status_code, 200)

        self.client.force_login(self.teacher_user)
        self.assertEqual(self.client.get(reverse('school:admin_timetable')).status_code, 404)
        self.assertEqual(self.client.get(reverse('school:period_list')).status_code, 404)
        teacher_page = self.client.get(reverse('school:teacher_timetable'))
        self.assertEqual(teacher_page.status_code, 200)
        self.assertContains(teacher_page, 'Biology')
        self.assertEqual(self.client.get(reverse('school:teacher_timetable_lesson', args=[entry.pk])).status_code, 200)
        self.client.force_login(self.other_teacher_user)
        self.assertEqual(self.client.get(reverse('school:teacher_timetable_lesson', args=[entry.pk])).status_code, 404)

    def test_student_sees_only_the_published_timetable_for_their_enrolled_class(self):
        version = self.make_version(self.class_a)
        period = self.make_period(version)
        self.make_entry(version, period, self.offering_a, room='A-12')

        other_version = self.make_version(self.class_b)
        other_period = self.make_period(other_version)
        self.make_entry(other_version, other_period, self.class_b_other_offering, room='B-08')

        self.client.force_login(self.student_user)
        response = self.client.get(reverse('school:student_timetable'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Grade 8 · A')
        self.assertContains(response, 'Biology')
        self.assertContains(response, 'A-12')
        self.assertNotContains(response, 'English')
        self.assertNotContains(response, 'B-08')

    def test_admin_can_create_draft_add_lesson_publish_and_student_sees_it(self):
        SchoolPeriod.objects.create(
            name='Period 1',
            starts_at=time(8, 0),
            ends_at=time(8, 40),
            kind=SchoolPeriod.Kind.TEACHING,
            display_order=1,
        )
        self.client.force_login(self.admin)
        class_url = reverse('school:class_timetable', args=[self.class_a.pk])
        created = self.client.post(
            class_url,
            {'action': 'create_draft', 'effective_from': timezone.localdate().isoformat()},
        )
        self.assertEqual(created.status_code, 302)
        draft = TimetableVersion.objects.get(academic_class=self.class_a, state=TimetableVersion.State.DRAFT)
        period = draft.periods.get()

        added = self.client.post(
            class_url,
            {
                'action': 'add_entry',
                'version_id': draft.pk,
                'weekday': TimetableEntry.Weekday.MONDAY,
                'period': period.pk,
                'class_subject': self.offering_a.pk,
                'room': 'A-12',
            },
        )
        self.assertEqual(added.status_code, 302)
        self.assertEqual(draft.entries.count(), 1)

        published = self.client.post(class_url, {'action': 'publish', 'version_id': draft.pk})
        self.assertEqual(published.status_code, 302)
        draft.refresh_from_db()
        self.assertEqual(draft.state, TimetableVersion.State.PUBLISHED)

        self.client.force_login(self.student_user)
        portal = self.client.get(reverse('school:student_timetable'))
        self.assertEqual(portal.status_code, 200)
        self.assertContains(portal, 'Biology')
        self.assertContains(portal, 'A-12')
