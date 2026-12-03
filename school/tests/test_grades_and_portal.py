from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook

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
