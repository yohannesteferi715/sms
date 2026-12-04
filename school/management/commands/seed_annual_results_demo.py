"""Seed ten demo students with submitted marks for review across two school years."""

from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from school.models import (
    AcademicClass,
    AcademicTerm,
    AnnualEnrollment,
    AssessmentMark,
    AssessmentRule,
    AssessmentType,
    ClassSubject,
    PromotionRule,
    Student,
    StudentSemesterReview,
    Subject,
    TeacherProfile,
    User,
)


STUDENTS = [
    ('Mimi', 'Bekele', Student.Gender.FEMALE),
    ('Dawit', 'Tadesse', Student.Gender.MALE),
    ('Hana', 'Kebede', Student.Gender.FEMALE),
    ('Yonas', 'Tesfaye', Student.Gender.MALE),
    ('Sara', 'Abebe', Student.Gender.FEMALE),
    ('Liya', 'Getachew', Student.Gender.FEMALE),
    ('Nati', 'Girma', Student.Gender.MALE),
    ('Rahel', 'Worku', Student.Gender.FEMALE),
    ('Elias', 'Mekonnen', Student.Gender.MALE),
    ('Selam', 'Alemu', Student.Gender.FEMALE),
]

YEARS = [
    {
        'year': '2024/2025', 'grade': Student.GradeLevel.EIGHTH,
        'semesters': [
            ('1st Semester', date(2024, 9, 2), date(2025, 1, 31), 1),
            ('2nd Semester', date(2025, 2, 3), date(2025, 6, 30), 2),
        ],
    },
    {
        'year': '2025/2026', 'grade': Student.GradeLevel.NINTH,
        'semesters': [
            ('1st Semester', date(2025, 9, 1), date(2026, 1, 30), 1),
            ('2nd Semester', date(2026, 2, 2), date(2026, 6, 30), 2),
        ],
    },
]

SUBJECTS = [
    ('DEMO-MATH', 'Mathematics'),
    ('DEMO-ENG', 'English'),
    ('DEMO-SCI', 'Science'),
]

ASSESSMENTS = [
    ('Coursework', Decimal('20.00')),
    ('Midterm', Decimal('30.00')),
    ('Final Exam', Decimal('50.00')),
]


class Command(BaseCommand):
    help = 'Create ten sample students, submitted marks, and review-ready results for two academic years.'

    @transaction.atomic
    def handle(self, *args, **options):
        teacher = self._teacher()
        subjects = [Subject.objects.get_or_create(code=code, defaults={'name': name})[0] for code, name in SUBJECTS]
        assessment_types = [
            AssessmentType.objects.get_or_create(name=name, defaults={'sort_order': index})[0]
            for index, (name, _maximum) in enumerate(ASSESSMENTS, start=1)
        ]
        students = []
        for index, (first_name, last_name, gender) in enumerate(STUDENTS, start=1):
            student, _created = Student.objects.get_or_create(
                student_id=f'SEED-{index:03d}',
                defaults={
                    'first_name': first_name,
                    'last_name': last_name,
                    'grade_level': Student.GradeLevel.NINTH,
                    'gender': gender,
                    'enrollment_date': date(2024, 9, 2),
                    'guardian_name': f'{last_name} family',
                    'guardian_phone': f'091100{index:04d}',
                },
            )
            students.append(student)
            portal_user, user_created = User.objects.get_or_create(
                username=f'seed-{index:03d}',
                defaults={'first_name': first_name, 'last_name': last_name, 'role': User.Role.STUDENT, 'is_staff': False},
            )
            if user_created:
                portal_user.set_password('DemoStudent2026!')
                portal_user.save(update_fields=['password'])
            if student.user_id != portal_user.pk:
                student.user = portal_user
                student.save(update_fields=['user'])

        enrollments_created = 0
        for year_index, year_data in enumerate(YEARS):
            academic_class, _ = AcademicClass.objects.get_or_create(
                school_year=year_data['year'],
                grade_level=year_data['grade'],
                section_code='A',
                defaults={'max_students': 35},
            )
            terms = []
            for name, starts_on, ends_on, sort_order in year_data['semesters']:
                term, _ = AcademicTerm.objects.get_or_create(
                    school_year=year_data['year'],
                    name=name,
                    defaults={
                        'starts_on': starts_on,
                        'ends_on': ends_on,
                        'sort_order': sort_order,
                        'is_current': False,
                    },
                )
                terms.append(term)

            PromotionRule.objects.get_or_create(
                school_year=year_data['year'],
                defaults={
                    'minimum_annual_average': Decimal('50.00'),
                    'minimum_subject_average': Decimal('40.00'),
                    'maximum_failed_subjects': 1,
                },
            )

            offerings = []
            for subject in subjects:
                offering, _ = ClassSubject.objects.get_or_create(
                    academic_class=academic_class,
                    subject=subject,
                    defaults={'teacher': teacher},
                )
                offerings.append(offering)

            year_enrollments = []
            for student in students:
                enrollment, created = AnnualEnrollment.objects.get_or_create(
                    student=student,
                    academic_class=academic_class,
                    defaults={
                        'status': AnnualEnrollment.Status.PROMOTED if year_index == 0 else AnnualEnrollment.Status.ACTIVE,
                    },
                )
                enrollments_created += int(created)
                year_enrollments.append(enrollment)

            for student_index, enrollment in enumerate(year_enrollments):
                for subject_index, offering in enumerate(offerings):
                    for semester_index, term in enumerate(terms):
                        for assessment_index, (assessment_name, maximum) in enumerate(ASSESSMENTS):
                            assessment_type = assessment_types[assessment_index]
                            assessment_rule, _ = AssessmentRule.objects.get_or_create(
                                class_subject=offering,
                                term=term,
                                assessment_type=assessment_type,
                                defaults={'max_points': maximum},
                            )
                            percent = Decimal(68 + ((student_index * 3 + subject_index * 2 + semester_index * 3 + year_index * 2) % 30))
                            points = (assessment_rule.max_points * percent / Decimal('100')).quantize(Decimal('0.01'))
                            AssessmentMark.objects.get_or_create(
                                enrollment=enrollment,
                                assessment_rule=assessment_rule,
                                defaults={'points': points, 'is_finalized': True},
                            )
                awaiting = year_index == 1 and student_index == len(year_enrollments) - 1
                for offering in offerings:
                    for term in terms:
                        StudentSemesterReview.objects.get_or_create(
                            enrollment=enrollment,
                            class_subject=offering,
                            term=term,
                            defaults={
                                'status': StudentSemesterReview.Status.PENDING if awaiting else StudentSemesterReview.Status.ACCEPTED,
                                'reviewed_at': None if awaiting else timezone.now(),
                            },
                        )

        self.stdout.write(self.style.SUCCESS(
            f'Demo academic records ready: {len(students)} students, '
            f'{enrollments_created} new annual enrollments, with submitted marks across 2024/2025 and 2025/2026. '
            'Student logins: seed-001 through seed-010; password: DemoStudent2026!. '
            'In 2025/2026 seed-010 still needs to accept results. Generate the official roster from Annual Academics → Result management after acceptance.'
        ))

    @staticmethod
    def _teacher():
        user, created = User.objects.get_or_create(
            username='seed_academic_teacher',
            defaults={
                'first_name': 'Demo',
                'last_name': 'Teacher',
                'role': User.Role.TEACHER,
                'is_staff': False,
            },
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=['password'])
        teacher, _ = TeacherProfile.objects.get_or_create(
            user=user,
            defaults={'employee_id': 'SEED-TEACHER', 'department': 'Core Subjects'},
        )
        return teacher
