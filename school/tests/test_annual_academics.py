from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile

from school.annual_results import annual_result
from school.models import (
    AcademicClass,
    AnnualAttendanceRecord,
    AcademicTerm,
    AnnualLearningTask,
    AnnualEnrollment,
    AssessmentMark,
    AssessmentRule,
    AssessmentType,
    ClassSubject,
    PromotionRule,
    AttendanceCorrection,
    AttendanceSession,
    LearningTaskSubmission,
    StudentTaskNotification,
    Student,
    Subject,
    TeacherProfile,
)

User = get_user_model()


class AnnualAcademicStructureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher_user = User.objects.create_user(username='annual_teacher', password='pass')
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='T-ANNUAL')
        cls.other_user = User.objects.create_user(username='other_teacher', password='pass')
        cls.other_teacher = TeacherProfile.objects.create(user=cls.other_user, employee_id='T-OTHER')
        cls.student_user = User.objects.create_user(username='annual_student', password='pass', role=User.Role.STUDENT)
        cls.student = Student.objects.create(
            student_id='AN-001', first_name='Amina', last_name='Student', grade_level=8,
            user=cls.student_user,
        )
        cls.academic_class = AcademicClass.objects.create(grade_level=8, section_code='B', school_year='2026/2027')
        cls.enrollment = AnnualEnrollment.objects.create(student=cls.student, academic_class=cls.academic_class)
        cls.subject = Subject.objects.create(code='MATH8', name='Mathematics')
        cls.offering = ClassSubject.objects.create(academic_class=cls.academic_class, subject=cls.subject, teacher=cls.teacher)
        cls.term1 = AcademicTerm.objects.create(
            name='1st Semester', school_year='2026/2027', starts_on=date(2025, 9, 1),
            ends_on=date(2026, 1, 31), sort_order=1,
        )
        cls.term2 = AcademicTerm.objects.create(
            name='2nd Semester', school_year='2026/2027', starts_on=date(2026, 2, 1),
            ends_on=date(2026, 6, 30), sort_order=2,
        )
        cls.assignment_type, _ = AssessmentType.objects.get_or_create(name='Assignment', defaults={'sort_order': 1})
        cls.exam_type, _ = AssessmentType.objects.get_or_create(name='Final Exam', defaults={'sort_order': 2})
        cls.rules = []
        for term in (cls.term1, cls.term2):
            cls.rules.append(AssessmentRule.objects.create(
                class_subject=cls.offering, term=term, assessment_type=cls.assignment_type,
                max_points=Decimal('10'),
            ))
            cls.rules.append(AssessmentRule.objects.create(
                class_subject=cls.offering, term=term, assessment_type=cls.exam_type,
                max_points=Decimal('40'),
            ))
        cls.promotion_rule = PromotionRule.objects.create(
            school_year='2026/2027', minimum_annual_average=Decimal('50'),
        )

    def test_annual_result_averages_two_semesters_and_uses_subject_count(self):
        for rule, points in zip(self.rules, (8, 32, 9, 31)):
            AssessmentMark.objects.create(enrollment=self.enrollment, assessment_rule=rule, points=Decimal(points))
        result = annual_result(self.enrollment)
        # Semester totals are percentages: 80% and 80%.
        self.assertEqual(result['rows'][0]['annual_average'], Decimal('80'))
        self.assertEqual(result['overall_average'], Decimal('80'))
        self.assertEqual(result['status'], 'PASSED')

    def test_annual_pass_fail_is_pending_before_second_semester_ends(self):
        for rule, points in zip(self.rules, (8, 32, 9, 31)):
            AssessmentMark.objects.create(enrollment=self.enrollment, assessment_rule=rule, points=Decimal(points))
        self.term2.ends_on = date(2027, 6, 30)
        self.term2.save()
        result = annual_result(self.enrollment)
        self.assertEqual(result['overall_average'], Decimal('80'))
        self.assertIsNone(result['status'])

    def test_annual_enrollment_rejects_student_grade_mismatch(self):
        enrollment = AnnualEnrollment(student=self.student, academic_class=AcademicClass(
            grade_level=9, section_code='A', school_year='2026/2027',
        ))
        with self.assertRaises(Exception):
            enrollment.full_clean()

    def test_teacher_can_enter_marks_for_assigned_offering(self):
        self.client.force_login(self.teacher_user)
        url = reverse('school:teacher_assessments')
        response = self.client.get(url, {'class_subject': self.offering.pk, 'term': self.term1.pk})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Amina Student')
        rule = self.rules[0]
        response = self.client.post(url, {
            'class_subject': self.offering.pk, 'term': self.term1.pk,
            f'mark_{self.enrollment.pk}_{rule.pk}': '8',
            f'mark_{self.enrollment.pk}_{self.rules[1].pk}': '32',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AssessmentMark.objects.get(enrollment=self.enrollment, assessment_rule=rule).points, Decimal('8'))

    def test_teacher_cannot_access_another_teachers_offering(self):
        subject = Subject.objects.create(code='ENG8', name='English')
        other_offering = ClassSubject.objects.create(
            academic_class=self.academic_class, subject=subject, teacher=self.other_teacher,
        )
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('school:teacher_assessments'), {'class_subject': other_offering.pk})
        self.assertIsNone(response.context['selected_offering'])

    def test_school_admin_can_manage_annual_structure_in_staff_ui(self):
        admin = User.objects.create_user(username='annual_admin', password='pass', role=User.Role.ADMIN)
        self.client.force_login(admin)
        for route in (
            'academic_class_list', 'class_subject_list', 'annual_enrollment_list',
            'assessment_rule_list', 'promotion_rule_list',
        ):
            response = self.client.get(reverse(f'school:{route}'))
            self.assertEqual(response.status_code, 200, route)

    def test_student_portal_shows_annual_subject_results(self):
        for rule, points in zip(self.rules, (8, 32, 9, 31)):
            AssessmentMark.objects.create(enrollment=self.enrollment, assessment_rule=rule, points=Decimal(points), is_finalized=True)
        admin = User.objects.create_user(username='annual_result_admin', password='pass', role=User.Role.ADMIN)
        self.client.force_login(admin)
        self.client.post(reverse('school:result_management'), {
            'academic_class': self.academic_class.pk, 'result_type': 'annual', 'action': 'generate',
        })
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('school:my_dashboard'))
        self.assertContains(response, 'Annual enrollment and results')
        self.assertContains(response, 'Mathematics')
        self.assertContains(response, 'PASSED')

    def test_published_homework_is_scoped_to_enrolled_class_and_student_can_submit(self):
        task = AnnualLearningTask.objects.create(
            class_subject=self.offering, term=self.term1, created_by=self.teacher_user,
            kind=AnnualLearningTask.Kind.HOMEWORK, title='Quadratic Equations',
            topic='Introduction', pages='45–47', instructions='Complete exercises 1–10.',
            assigned_on=date(2026, 1, 10), due_date=date(2026, 1, 15),
            published=True, allow_submission=True,
        )
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('school:student_homework'))
        self.assertContains(response, 'Quadratic Equations')
        response = self.client.post(reverse('school:student_task_detail', kwargs={'pk': task.pk}), {
            'text_response': 'Finished the exercises.',
        })
        self.assertEqual(response.status_code, 302)
        submission = LearningTaskSubmission.objects.get(task=task, enrollment=self.enrollment)
        self.assertEqual(submission.text_response, 'Finished the exercises.')

    def test_students_cannot_download_official_result_or_transcript_pdf(self):
        self.client.force_login(self.student_user)
        response = self.client.get(f'/my/results/{self.enrollment.pk}/download/')
        self.assertEqual(response.status_code, 404)

    def test_teacher_task_publication_notifies_only_its_class(self):
        other_student = Student.objects.create(student_id='AN-002', first_name='Other', last_name='Class', grade_level=8)
        other_class = AcademicClass.objects.create(grade_level=8, section_code='A', school_year='2026/2027')
        AnnualEnrollment.objects.create(student=other_student, academic_class=other_class)
        self.client.force_login(self.teacher_user)
        response = self.client.post(reverse('school:teacher_task_list'), {
            'class_subject': self.offering.pk, 'kind': 'homework', 'title': 'Cells',
            'assigned_on': '2026-01-10', 'due_date': '2026-01-12', 'published': 'on',
            'allow_submission': 'on', 'term': self.term1.pk,
        })
        self.assertEqual(response.status_code, 302)
        notice = StudentTaskNotification.objects.get(enrollment=self.enrollment)
        self.assertEqual(notice.kind, StudentTaskNotification.Kind.PUBLISHED)
        self.assertFalse(StudentTaskNotification.objects.filter(enrollment__student=other_student).exists())

    def test_submission_file_download_is_limited_to_owner(self):
        task = AnnualLearningTask.objects.create(
            class_subject=self.offering, created_by=self.teacher_user,
            kind=AnnualLearningTask.Kind.ASSIGNMENT, title='Upload', assigned_on=date(2026, 1, 10),
            published=True, allow_submission=True,
        )
        submission = LearningTaskSubmission.objects.create(
            task=task, enrollment=self.enrollment, text_response='file',
            attachment=SimpleUploadedFile('work.pdf', b'pdf-data', content_type='application/pdf'),
        )
        other_user = User.objects.create_user(username='another_student', password='pass', role=User.Role.STUDENT)
        Student.objects.create(student_id='AN-003', first_name='Another', last_name='Student', grade_level=8, user=other_user)
        self.client.force_login(other_user)
        self.assertEqual(self.client.get(reverse('school:submission_download', kwargs={'pk': submission.pk})).status_code, 404)
        self.client.force_login(self.student_user)
        self.assertEqual(self.client.get(reverse('school:submission_download', kwargs={'pk': submission.pk})).status_code, 200)

    def test_teacher_takes_session_attendance_and_corrections_are_audited(self):
        self.client.force_login(self.teacher_user)
        url = reverse('school:teacher_annual_attendance')
        params = {'class_subject': self.offering.pk, 'term': self.term1.pk, 'date': '2026-01-10', 'period': 2}
        response = self.client.post(url, {**params, f'status_{self.enrollment.pk}': 'A', f'reason_{self.enrollment.pk}': 'sick'})
        self.assertEqual(response.status_code, 302)
        session = AttendanceSession.objects.get(class_subject=self.offering, session_date=date(2026,1,10), period=2)
        record = AnnualAttendanceRecord.objects.get(session=session, enrollment=self.enrollment)
        self.assertEqual(record.status, 'A')
        response = self.client.post(url, {**params, f'status_{self.enrollment.pk}': 'L'})
        record.refresh_from_db()
        self.assertEqual(record.status, 'L')
        self.assertEqual(AttendanceCorrection.objects.filter(attendance=record).count(), 1)

    def test_teacher_attendance_scope_excludes_unassigned_subject(self):
        other_user = User.objects.create_user(username='attendance_other', password='pass')
        other_teacher = TeacherProfile.objects.create(user=other_user, employee_id='T-ATT-OTHER')
        other_subject = Subject.objects.create(code='SCI8', name='Science')
        other_offering = ClassSubject.objects.create(academic_class=self.academic_class, subject=other_subject, teacher=other_teacher)
        self.client.force_login(self.teacher_user)
        response = self.client.get(reverse('school:teacher_annual_attendance'), {'class_subject': other_offering.pk})
        self.assertIsNone(response.context['offering'])

    def test_student_attendance_is_private_and_admin_analytics_exports(self):
        session = AttendanceSession.objects.create(class_subject=self.offering, term=self.term1, session_date=date(2026,1,10), period=1, recorded_by=self.teacher_user, finalized=True)
        AnnualAttendanceRecord.objects.create(session=session, enrollment=self.enrollment, status='A', reason='sick', recorded_by=self.teacher_user)
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('school:student_annual_attendance'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sick')
        admin_user = User.objects.create_user(username='attendance_admin', password='pass', role=User.Role.ADMIN)
        self.client.force_login(admin_user)
        dashboard = reverse('analytics:attendance_dashboard')
        self.assertEqual(self.client.get(dashboard).status_code, 200)
        self.assertEqual(self.client.get(dashboard, {'export': 'xlsx'}).status_code, 200)
        self.assertEqual(self.client.get(dashboard, {'export': 'pdf'}).status_code, 200)

