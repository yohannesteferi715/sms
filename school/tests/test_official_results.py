from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from school.models import (
    AcademicClass, AcademicTerm, AnnualEnrollment, AssessmentMark, AssessmentRule,
    AssessmentType, ClassSubject, OfficialResultRoster, OfficialStudentResult,
    PromotionRule, Student, Subject, TeacherProfile, User,
)


class OfficialResultWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(username='results_admin', password='pass', role=User.Role.ADMIN)
        cls.teacher_user = User.objects.create_user(username='results_teacher', password='pass', role=User.Role.TEACHER)
        cls.teacher = TeacherProfile.objects.create(user=cls.teacher_user, employee_id='RESULT-01')
        cls.student_user = User.objects.create_user(username='results_student', password='pass', role=User.Role.STUDENT)
        cls.student = Student.objects.create(student_id='RESULT-ST-01', first_name='Amina', last_name='Student', grade_level=8, user=cls.student_user)
        cls.academic_class = AcademicClass.objects.create(grade_level=8, section_code='B', school_year='2025/2026')
        cls.enrollment = AnnualEnrollment.objects.create(student=cls.student, academic_class=cls.academic_class)
        cls.subject = Subject.objects.create(code='RES-MATH', name='Mathematics')
        cls.offering = ClassSubject.objects.create(academic_class=cls.academic_class, subject=cls.subject, teacher=cls.teacher)
        cls.terms = [
            AcademicTerm.objects.create(name='Semester 1', school_year='2025/2026', starts_on=date(2025, 9, 1), ends_on=date(2026, 1, 31), sort_order=1),
            AcademicTerm.objects.create(name='Semester 2', school_year='2025/2026', starts_on=date(2026, 2, 1), ends_on=date(2026, 6, 30), sort_order=2),
        ]
        cls.kinds = [
            AssessmentType.objects.create(name='Coursework', sort_order=1),
            AssessmentType.objects.create(name='Exam', sort_order=2),
        ]
        cls.rules = [
            AssessmentRule.objects.create(class_subject=cls.offering, term=term, assessment_type=kind, max_points=Decimal('50'))
            for term in cls.terms for kind in cls.kinds
        ]
        PromotionRule.objects.create(school_year='2025/2026', minimum_annual_average=Decimal('50'))

    def _post_marks(self, finalize=False):
        response = None
        for term_index, term in enumerate(self.terms):
            data = {'class_subject': self.offering.pk, 'term': term.pk}
            for kind_index, rule in enumerate(self.rules[term_index * 2:term_index * 2 + 2]):
                value = ('40', '40')[kind_index] if term_index == 0 else ('45', '45')[kind_index]
                data[f'mark_{self.enrollment.pk}_{rule.pk}'] = value
            if finalize:
                data['finalize_marks'] = '1'
            response = self.client.post(reverse('school:teacher_assessments'), data)
        return response

    def _generate_annual_roster(self):
        return self.client.post(reverse('school:result_management'), {
            'academic_class': self.academic_class.pk,
            'result_type': 'annual',
            'action': 'generate',
        })

    def test_admin_must_finalize_complete_marks_before_official_roster_generation(self):
        self.client.force_login(self.admin)
        response = self._generate_annual_roster()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(OfficialResultRoster.objects.exists())

        self._post_marks(finalize=True)
        response = self._generate_annual_roster()
        self.assertEqual(response.status_code, 302)
        roster = OfficialResultRoster.objects.get()
        saved = OfficialStudentResult.objects.get(roster=roster, enrollment=self.enrollment)
        self.assertEqual(roster.version, 1)
        self.assertEqual(saved.status, 'PASSED')
        self.assertEqual(saved.overall_average, Decimal('85'))

        response = self._generate_annual_roster()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(OfficialResultRoster.objects.filter(academic_class=self.academic_class).count(), 2)
        self.assertEqual(list(OfficialResultRoster.objects.order_by('version').values_list('version', flat=True)), [1, 2])

    def test_official_roster_preview_pdf_notice_and_transcript_are_admin_only(self):
        self.client.force_login(self.admin)
        self._post_marks(finalize=True)
        self._generate_annual_roster()
        roster = OfficialResultRoster.objects.get()
        response = self.client.get(reverse('school:official_result_roster', args=[roster.pk]))
        self.assertContains(response, 'OFFICIAL NOTICE')
        pdf = self.client.get(reverse('school:official_result_pdf', args=[roster.pk]))
        self.assertEqual(pdf['Content-Type'], 'application/pdf')
        self.assertIn(b'physically signed and verified', pdf.content)
        transcript = self.client.get(reverse('school:official_student_transcript_pdf', args=[self.student.pk]))
        self.assertEqual(transcript['Content-Type'], 'application/pdf')
        self.assertIn(b'OFFICIAL STUDENT TRANSCRIPT', transcript.content)
        self.assertIn(b'SUBJECT', transcript.content)
        self.assertIn(b'SEMESTER 1', transcript.content)
        self.assertIn(b'SEMESTER 2', transcript.content)
        self.assertIn(b'ANNUAL', transcript.content)
        self.assertIn(b'OFFICIAL NOTICE', transcript.content)

        self.client.force_login(self.teacher_user)
        self.assertEqual(self.client.get(reverse('school:result_management')).status_code, 404)
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('school:student_results'))
        self.assertContains(response, 'Annual result')
        self.assertNotContains(response, 'Generate transcript')
        self.assertEqual(self.client.get(f'/my/results/{self.enrollment.pk}/download/').status_code, 404)

    def test_admin_can_generate_a_semester_result_using_finalized_marks(self):
        self.client.force_login(self.admin)
        self._post_marks(finalize=True)
        response = self.client.post(reverse('school:result_management'), {
            'academic_class': self.academic_class.pk,
            'result_type': 'semester',
            'term': self.terms[0].pk,
            'action': 'generate',
        })
        self.assertEqual(response.status_code, 302)
        roster = OfficialResultRoster.objects.get()
        result = OfficialStudentResult.objects.get(roster=roster)
        self.assertEqual(roster.result_type, OfficialResultRoster.ResultType.SEMESTER)
        self.assertEqual(roster.term_id, self.terms[0].pk)
        self.assertEqual(result.overall_average, Decimal('80'))
        self.assertEqual(result.status, 'PASSED')

    def test_teacher_cannot_change_a_finalized_mark(self):
        self.client.force_login(self.admin)
        self._post_marks(finalize=True)
        mark = AssessmentMark.objects.get(enrollment=self.enrollment, assessment_rule=self.rules[0])
        self.client.force_login(self.teacher_user)
        response = self.client.post(reverse('school:teacher_assessments'), {
            'class_subject': self.offering.pk,
            'term': self.terms[0].pk,
            f'mark_{self.enrollment.pk}_{self.rules[0].pk}': '10',
        })
        self.assertEqual(response.status_code, 302)
        mark.refresh_from_db()
        self.assertEqual(mark.points, Decimal('40'))
        self.assertTrue(mark.is_finalized)
