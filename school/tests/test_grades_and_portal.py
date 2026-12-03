from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook

from school.academic import enrollment_course_summary
from school.models import (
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
        cls.assessment_type = at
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


class GradeAndPortalRegressionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher_user = User.objects.create_user(
            username='reg_t',
            password='RegTeacherPass!99',
            role=User.Role.TEACHER,
        )
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='T-REG-1')
        cls.student_user = User.objects.create_user(
            username='reg_s',
            password='RegStudentPass!99',
            role=User.Role.STUDENT,
        )
        cls.student = Student.objects.create(
            student_id='REG001',
            first_name='Reg',
            last_name='Student',
            grade_level=Student.GradeLevel.TENTH,
            user=cls.student_user,
        )
        subj = Subject.objects.create(code='REG101', name='Regression Subject')
        cls.section = ClassSection.objects.create(
            subject=subj,
            teacher=cls.teacher,
            name='Reg Section',
            school_year='2025–2026',
        )
        cls.enrollment = Enrollment.objects.create(student=cls.student, section=cls.section)
        cls.atype, _ = AssessmentType.objects.get_or_create(name='Quiz', defaults={'sort_order': 20})
        cls.pub_asg = Assignment.objects.create(
            section=cls.section,
            assessment_type=cls.atype,
            title='Published Quiz',
            max_points=Decimal('100'),
            grades_published=True,
        )
        cls.hidden_asg = Assignment.objects.create(
            section=cls.section,
            assessment_type=cls.atype,
            title='Hidden Quiz',
            max_points=Decimal('100'),
            grades_published=False,
        )

    def test_manual_grade_entry_rejects_invalid_and_non_finite_values(self):
        grade = Grade.objects.create(
            enrollment=self.enrollment,
            assignment=self.pub_asg,
            points=Decimal('85'),
            comment='Good',
            student_acknowledgment=Grade.StudentAcknowledgment.ACCEPTED,
        )
        self.client.force_login(self.teacher_user)
        url = reverse('school:assignment_grades', kwargs={'pk': self.pub_asg.pk})

        for bad_val in ('NaN', 'Infinity', '-5', 'abc', '10000'):
            resp = self.client.post(
                url,
                {f'points_{self.enrollment.pk}': bad_val, f'comment_{self.enrollment.pk}': 'Good', 'grades_published': 'on'},
                follow=True,
            )
            self.assertEqual(resp.status_code, 200)
            self.assertNotContains(resp, 'Grades saved.')
            grade.refresh_from_db()
            self.assertEqual(grade.points, Decimal('85'))

    def test_grade_with_none_points_does_not_render_none_literal(self):
        Grade.objects.create(enrollment=self.enrollment, assignment=self.pub_asg, points=None)
        self.client.force_login(self.teacher_user)
        resp = self.client.get(reverse('school:assignment_grades', kwargs={'pk': self.pub_asg.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'value="None"')

    def test_excel_import_without_comment_column_preserves_comment_and_ack(self):
        grade = Grade.objects.create(
            enrollment=self.enrollment,
            assignment=self.pub_asg,
            points=Decimal('90'),
            comment='Keep this comment',
            student_acknowledgment=Grade.StudentAcknowledgment.ACCEPTED,
        )
        buf = BytesIO()
        wb = Workbook()
        ws = wb.active
        ws.append(['student_id', 'points'])
        ws.append(['REG001', 90])
        ws.append(['REG001', 'NaN'])
        wb.save(buf)
        buf.seek(0)
        upload = SimpleUploadedFile(
            'grades.xlsx',
            buf.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        self.client.force_login(self.teacher_user)
        resp = self.client.post(
            reverse('school:assignment_grades', kwargs={'pk': self.pub_asg.pk}),
            {'excel_import': '1', 'excel_file': upload},
        )
        self.assertEqual(resp.status_code, 302)
        grade.refresh_from_db()
        self.assertEqual(grade.comment, 'Keep this comment')
        self.assertEqual(grade.student_acknowledgment, Grade.StudentAcknowledgment.ACCEPTED)

    def test_student_transcript_graded_count_excludes_unpublished_and_my_class_shows_pending(self):
        Grade.objects.create(enrollment=self.enrollment, assignment=self.pub_asg, points=Decimal('80'))
        Grade.objects.create(enrollment=self.enrollment, assignment=self.hidden_asg, points=Decimal('95'))
        summary = enrollment_course_summary(self.enrollment, student_view=True)
        self.assertEqual(summary['graded_count'], 1)
        self.assertAlmostEqual(summary['course_pct'], 80.0)

        Grade.objects.filter(enrollment=self.enrollment, assignment=self.hidden_asg).delete()
        self.client.force_login(self.student_user)
        resp = self.client.get(
            reverse('school:my_class_detail', kwargs={'enrollment_pk': self.enrollment.pk})
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Pending')

    def test_accepting_after_rejection_clears_unread_rejection_notification(self):
        grade = Grade.objects.create(
            enrollment=self.enrollment,
            assignment=self.pub_asg,
            points=Decimal('75'),
            student_acknowledgment=Grade.StudentAcknowledgment.PENDING,
        )
        self.client.force_login(self.student_user)
        url = reverse('school:my_grade_response', kwargs={'grade_pk': grade.pk})
        self.client.post(url, {'action': 'reject', 'student_comment': 'Wrong total'})
        self.assertEqual(
            GradeFeedbackNotification.objects.filter(grade=grade, is_rejection=True, read=False).count(),
            1,
        )

        # Response form should not prefill the textarea with old rejection text
        class_resp = self.client.get(
            reverse('school:my_class_detail', kwargs={'enrollment_pk': self.enrollment.pk})
        )
        self.assertNotContains(class_resp, '>Wrong total</textarea>')

        # Accepting clears unread rejection notifications
        self.client.post(url, {'action': 'accept', 'student_comment': ''})
        self.assertEqual(
            GradeFeedbackNotification.objects.filter(grade=grade, is_rejection=True, read=False).count(),
            0,
        )
