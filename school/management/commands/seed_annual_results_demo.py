"""Seed ten demo students with two years of annual-class official results."""

from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max

from school.models import (
    AcademicClass,
    AcademicTerm,
    AnnualEnrollment,
    AssessmentMark,
    AssessmentRule,
    AssessmentType,
    ClassSubject,
    OfficialResultRoster,
    OfficialStudentResult,
    PromotionRule,
    Student,
    Subject,
    TeacherProfile,
    User,
)
from school.views.official_results import _make_roster_rows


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
    help = 'Create ten sample students, semester marks, and published results for two academic years.'

    @transaction.atomic
    def handle(self, *args, **options):
        administrator = User.objects.filter(role=User.Role.ADMIN).order_by('id').first()
        if administrator is None:
            administrator = User.objects.filter(is_superuser=True).order_by('id').first()
        if administrator is None:
            raise CommandError('Create a school administrator before seeding official result history.')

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

        enrollments_created = 0
        rosters_created = 0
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

            for result_type, term in [
                (OfficialResultRoster.ResultType.SEMESTER, terms[0]),
                (OfficialResultRoster.ResultType.SEMESTER, terms[1]),
                (OfficialResultRoster.ResultType.ANNUAL, None),
            ]:
                existing = OfficialResultRoster.objects.filter(
                    academic_class=academic_class,
                    result_type=result_type,
                    term=term,
                ).order_by('-version').first()
                if existing:
                    continue
                roster_rows, missing = _make_roster_rows(academic_class, result_type, term)
                if missing:
                    raise CommandError(f'Cannot create {year_data["year"]} demo results: {"; ".join(missing[:3])}')
                version = (OfficialResultRoster.objects.filter(
                    academic_class=academic_class,
                    result_type=result_type,
                    term=term,
                ).aggregate(value=Max('version'))['value'] or 0) + 1
                roster = OfficialResultRoster.objects.create(
                    academic_class=academic_class,
                    result_type=result_type,
                    term=term,
                    version=version,
                    generated_by=administrator,
                    published=True,
                )
                OfficialStudentResult.objects.bulk_create([
                    OfficialStudentResult(
                        roster=roster,
                        enrollment=row['enrollment'],
                        overall_average=row['overall_average'],
                        status=row['status'],
                        subject_results=row['subjects'],
                    ) for row in roster_rows
                ])
                rosters_created += 1

        self.stdout.write(self.style.SUCCESS(
            f'Demo academic records ready: {len(students)} students, '
            f'{enrollments_created} new annual enrollments, {rosters_created} new official rosters '
            'across 2024/2025 and 2025/2026.'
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
