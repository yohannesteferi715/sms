"""Guarantee demo portal user + published grades so /my/ shows the results table."""

from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from school.models import (
    AcademicTerm,
    Assignment,
    AssessmentType,
    ClassSection,
    Enrollment,
    Grade,
    Student,
    Subject,
    User,
)


class Command(BaseCommand):
    help = (
        'Links student S001 to jlee/student123 if needed, ensures enrollment in Algebra I, '
        'and published grades so the student dashboard shows scores + accept/reject.'
    )

    @transaction.atomic
    def handle(self, *args, **options):
        year = '2025–2026'
        subj = Subject.objects.filter(code='MATH101').first()
        if not subj:
            self.stdout.write(
                self.style.ERROR('No MATH101 subject. Run: python manage.py seed_school')
            )
            return

        section = ClassSection.objects.filter(
            subject=subj,
            name='Algebra I — Period 2',
            school_year=year,
        ).first()
        if not section:
            self.stdout.write(
                self.style.ERROR('Demo section not found. Run: python manage.py seed_school')
            )
            return

        student = Student.objects.filter(student_id='S001').first()
        if not student:
            self.stdout.write(
                self.style.ERROR('Student S001 not found. Run: python manage.py seed_school')
            )
            return

        user, created = User.objects.get_or_create(
            username='jlee',
            defaults={
                'first_name': student.first_name,
                'last_name': student.last_name,
                'email': student.email or '',
            },
        )
        if created:
            user.set_password('student123')
        user.role = User.Role.STUDENT
        user.is_staff = False
        user.save()
        if not student.user_id or student.user_id != user.pk:
            student.user = user
            student.save(update_fields=['user'])

        Enrollment.objects.get_or_create(student=student, section=section)

        quiz_type, _ = AssessmentType.objects.get_or_create(name='Quiz', defaults={'sort_order': 20})
        fall = (
            AcademicTerm.objects.filter(school_year=year, name='1st Semester').first()
            or AcademicTerm.objects.filter(school_year=year, name='Fall semester').first()
        )

        asg_defaults = {
            'max_points': Decimal('50'),
            'due_date': date.today(),
            'assessment_type': quiz_type,
            'grades_published': True,
        }
        if fall:
            asg_defaults['term'] = fall

        hw, _ = Assignment.objects.update_or_create(
            section=section,
            title='Linear equations quiz',
            defaults=asg_defaults,
        )
        hw.grades_published = True
        hw.save(update_fields=['grades_published'])

        en = Enrollment.objects.get(student=student, section=section)
        Grade.objects.update_or_create(
            enrollment=en,
            assignment=hw,
            defaults={
                'points': Decimal('42'),
                'comment': 'Demo: teacher feedback you can read on My portal.',
                'student_acknowledgment': Grade.StudentAcknowledgment.PENDING,
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                'Portal demo ready.\n'
                '  • Student login: jlee / student123\n'
                '  • Open: /my/  (or click Student portal after login)\n'
                'You should see “Recent published results” with Accept / Reject.'
            )
        )
