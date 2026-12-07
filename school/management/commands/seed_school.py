from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from school.models import (
    AcademicClass,
    AcademicTerm,
    Announcement,
    AssessmentType,
    Assignment,
    AnnualEnrollment,
    ClassSection,
    ClassSubject,
    Enrollment,
    Grade,
    SchoolCalendarEvent,
    Student,
    StudentGroup,
    StudentGroupType,
    Subject,
    TeacherProfile,
    TimetableSlot,
    User,
)


class Command(BaseCommand):
    help = 'Load demo subjects, teachers, students, sections, enrollments, sample grades.'

    @transaction.atomic
    def handle(self, *args, **options):
        if User.objects.filter(username='admin').exists():
            self.stdout.write(self.style.WARNING('Demo data partially skipped: user admin already exists.'))
        else:
            admin = User.objects.create_superuser(
                username='admin',
                email='admin@riverside.edu',
                password='admin123',
                first_name='Alex',
                last_name='Administrator',
            )
            admin.role = User.Role.ADMIN
            admin.save()
            self.stdout.write(self.style.SUCCESS('Created admin / admin123 (change password in production).'))

        subj_alg, _ = Subject.objects.get_or_create(code='MATH101', defaults={'name': 'Algebra I'})
        subj_eng, _ = Subject.objects.get_or_create(code='ENG201', defaults={'name': 'English Literature'})
        subj_bio, _ = Subject.objects.get_or_create(code='SCI110', defaults={'name': 'Biology'})

        t_user, created = User.objects.get_or_create(
            username='mgarcia',
            defaults={
                'first_name': 'Maria',
                'last_name': 'Garcia',
                'email': 'mgarcia@riverside.edu',
                'role': User.Role.TEACHER,
                'is_staff': False,
            },
        )
        if created:
            t_user.set_password('teacher123')
            t_user.save()
        teacher1, _ = TeacherProfile.objects.get_or_create(
            user=t_user,
            defaults={'employee_id': 'T-1001', 'department': 'Mathematics', 'phone': '555-0100'},
        )

        t2_user, created = User.objects.get_or_create(
            username='jchen',
            defaults={
                'first_name': 'James',
                'last_name': 'Chen',
                'email': 'jchen@riverside.edu',
                'role': User.Role.TEACHER,
                'is_staff': False,
            },
        )
        if created:
            t2_user.set_password('teacher123')
            t2_user.save()
        teacher2, _ = TeacherProfile.objects.get_or_create(
            user=t2_user,
            defaults={'employee_id': 'T-1002', 'department': 'Science', 'phone': '555-0101'},
        )

        year = '2025–2026'
        fall, _ = AcademicTerm.objects.get_or_create(
            school_year=year,
            name='1st Semester',
            defaults={
                'starts_on': date(2025, 9, 11),
                'ends_on': date(2026, 1, 31),
                'sort_order': 1,
                'is_current': True,
            },
        )
        AcademicTerm.objects.get_or_create(
            school_year=year,
            name='2nd Semester',
            defaults={
                'starts_on': date(2026, 2, 1),
                'ends_on': date(2026, 6, 30),
                'sort_order': 2,
                'is_current': False,
            },
        )

        sec1, _ = ClassSection.objects.get_or_create(
            subject=subj_alg,
            teacher=teacher1,
            name='Algebra I — Period 2',
            defaults={'room': '204', 'period': 2, 'school_year': year},
        )
        sec2, _ = ClassSection.objects.get_or_create(
            subject=subj_bio,
            teacher=teacher2,
            name='Biology — Period 4',
            defaults={'room': 'Lab A', 'period': 4, 'school_year': year},
        )
        sec3, _ = ClassSection.objects.get_or_create(
            subject=subj_eng,
            teacher=teacher1,
            name='English Lit — Period 5',
            defaults={'room': '112', 'period': 5, 'school_year': year},
        )

        demo_students = [
            ('S001', 'Jordan', 'Lee', Student.GradeLevel.NINTH, Student.Gender.MALE),
            ('S002', 'Sam', 'Rivera', Student.GradeLevel.TENTH, Student.Gender.FEMALE),
            ('S003', 'Taylor', 'Nguyen', Student.GradeLevel.ELEVENTH, Student.Gender.FEMALE),
            ('S004', 'Riley', 'Patel', Student.GradeLevel.TWELFTH, Student.Gender.FEMALE),
            ('S005', 'Casey', 'Brown', Student.GradeLevel.TENTH, Student.Gender.MALE),
        ]
        students = []
        for sid, fn, ln, gl, gender in demo_students:
            st, created = Student.objects.get_or_create(
                student_id=sid,
                defaults={
                    'first_name': fn,
                    'last_name': ln,
                    'grade_level': gl,
                    'gender': gender,
                    'enrollment_date': date.today(),
                    'guardian_name': f'{fn} Parent',
                    'guardian_phone': '555-2000',
                },
            )
            if not created and st.gender not in (Student.Gender.FEMALE, Student.Gender.MALE):
                st.gender = gender
                st.save(update_fields=['gender'])
            students.append(st)

        for st in students[:4]:
            Enrollment.objects.get_or_create(student=st, section=sec1)
        for st in students[1:4]:
            Enrollment.objects.get_or_create(student=st, section=sec2)
        for st in students:
            Enrollment.objects.get_or_create(student=st, section=sec3)

        gt_club, _ = StudentGroupType.objects.get_or_create(
            name='Club',
            defaults={
                'description': 'Extracurricular clubs and organizations.',
                'sort_order': 10,
            },
        )
        StudentGroupType.objects.get_or_create(
            name='Sports team',
            defaults={'description': 'Athletic teams.', 'sort_order': 20},
        )
        StudentGroupType.objects.get_or_create(
            name='Advisory',
            defaults={'description': 'Homeroom or advisory cohorts.', 'sort_order': 30},
        )
        StudentGroupType.objects.get_or_create(
            name='Intervention',
            defaults={
                'description': 'Academic or behavioral support groups.',
                'sort_order': 40,
            },
        )
        demo_grp, _ = StudentGroup.objects.get_or_create(
            group_type=gt_club,
            school_year=year,
            name='Coding Club',
            defaults={'notes': 'Seeded demo group.'},
        )
        if students:
            demo_grp.students.add(*students[:3])

        quiz_type, _ = AssessmentType.objects.get_or_create(name='Quiz', defaults={'sort_order': 20})
        hw, hw_created = Assignment.objects.get_or_create(
            section=sec1,
            title='Linear equations quiz',
            defaults={
                'max_points': Decimal('50'),
                'due_date': date.today(),
                'term': fall,
                'assessment_type': quiz_type,
            },
        )
        if not hw_created:
            hw.term = fall
            if not hw.assessment_type_id:
                hw.assessment_type = quiz_type
            hw.save(update_fields=['term', 'assessment_type'])

        admin_user = User.objects.filter(username='admin').first()
        if admin_user and not SchoolCalendarEvent.objects.filter(
            title__in=('1st Semester midterm week', 'Fall midterm week')
        ).exists():
            SchoolCalendarEvent.objects.get_or_create(
                title='1st Semester midterm week',
                event_date=date(2025, 10, 13),
                defaults={
                    'body': 'Study guides posted in each class.',
                    'audience': SchoolCalendarEvent.Audience.EVERYONE,
                    'created_by': admin_user,
                },
            )
            SchoolCalendarEvent.objects.get_or_create(
                title='Staff professional development (no students)',
                event_date=date(2025, 11, 7),
                defaults={
                    'body': 'Students do not attend; asynchronous work may be assigned.',
                    'audience': SchoolCalendarEvent.Audience.STAFF,
                    'created_by': admin_user,
                },
            )
            SchoolCalendarEvent.objects.get_or_create(
                title='Winter formal',
                event_date=date(2025, 12, 6),
                defaults={
                    'body': 'Gymnasium · 7pm',
                    'audience': SchoolCalendarEvent.Audience.STUDENTS,
                    'created_by': admin_user,
                },
            )
        if admin_user and not Announcement.objects.exists():
            Announcement.objects.create(
                title='Welcome to the student information system',
                body=(
                    'Staff can post announcements here. Admins can set visibility to '
                    'all staff or administrators only, and optional expiry dates.'
                ),
                author=admin_user,
                visibility=Announcement.Visibility.ALL_STAFF,
                visible_to_students=True,
                pinned=True,
            )

        jordan = Student.objects.filter(student_id='S001').first()
        if jordan and not jordan.user_id and not User.objects.filter(username='jlee').exists():
            ju = User.objects.create_user(
                username='jlee',
                password='student123',
                email=jordan.email or '',
                first_name=jordan.first_name,
                last_name=jordan.last_name,
            )
            ju.role = User.Role.STUDENT
            ju.is_staff = False
            ju.save(update_fields=['role', 'is_staff'])
            jordan.user = ju
            jordan.save(update_fields=['user'])

        for en in sec1.enrollments.all():
            Grade.objects.update_or_create(
                enrollment=en,
                assignment=hw,
                defaults={'points': Decimal('42')},
            )

        # ── New academic-class system (used by the timetable feature) ──
        year = '2025–2026'
        grade_levels = sorted({st.grade_level for st in students})
        classes = {}
        for gl in grade_levels:
            ac, _ = AcademicClass.objects.get_or_create(
                school_year=year, grade_level=gl, section_code='A',
                defaults={'max_students': 35, 'is_active': True},
            )
            classes[gl] = ac

        subj_math, _ = Subject.objects.get_or_create(code='MATH101', defaults={'name': 'Algebra I'})
        subj_eng, _ = Subject.objects.get_or_create(code='ENG201', defaults={'name': 'English Literature'})
        subj_bio, _ = Subject.objects.get_or_create(code='SCI110', defaults={'name': 'Biology'})

        teachers = [teacher1, teacher2]
        # ClassSubject offerings (subject + teacher per class)
        for gl, ac in classes.items():
            subjects = [subj_math, subj_eng]
            if gl == 9:
                subjects.append(subj_bio)
            for i, subject in enumerate(subjects):
                ClassSubject.objects.get_or_create(
                    academic_class=ac, subject=subject,
                    defaults={'teacher': teachers[i % len(teachers)]},
                )

        # Annual enrollments (match student grade level to class grade)
        for st in students:
            target_class = classes[st.grade_level]
            AnnualEnrollment.objects.get_or_create(
                student=st, academic_class=target_class,
                defaults={'status': AnnualEnrollment.Status.ACTIVE},
            )

        # Timetable slots: Mon–Fri grid, periods 1–6, per class
        weekday_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']
        for ac in classes.values():
            offerings = list(ClassSubject.objects.filter(academic_class=ac))
            if not offerings:
                continue
            idx = 0
            for day in range(5):  # Monday to Friday
                for period in range(1, 7):  # periods 1..6
                    offering = offerings[idx % len(offerings)]
                    TimetableSlot.objects.get_or_create(
                        academic_class=ac, weekday=day, period_number=period,
                        defaults={
                            'kind': TimetableSlot.Kind.TEACHING,
                            'class_subject': offering,
                            'room': f'Room {100 + ac.grade_level}',
                        },
                    )
                    idx += 1

        self.stdout.write(
            self.style.SUCCESS(
                'Demo school data ready. Teachers: mgarcia / teacher123, jchen / teacher123, '
                'teacher / 715. Student portal (if created): jlee / student123. '
                'Timetable seeded for Grade 9A and Grade 10A.'
            )
        )
