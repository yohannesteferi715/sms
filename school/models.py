from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.urls import reverse


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'admin', 'Administrator'
        TEACHER = 'teacher', 'Teacher'
        STUDENT = 'student', 'Student'

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.TEACHER)

    @property
    def is_school_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_student_user(self):
        return self.role == self.Role.STUDENT

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)


class TeacherProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_profile')
    employee_id = models.CharField(max_length=32, unique=True)
    phone = models.CharField(max_length=32, blank=True)
    department = models.CharField(max_length=128, blank=True)

    class Meta:
        ordering = ['user__last_name', 'user__first_name']

    def __str__(self):
        return self.user.get_full_name() or self.user.username

    def get_absolute_url(self):
        return reverse('school:teacher_detail', kwargs={'pk': self.pk})


class Student(models.Model):
    class GradeLevel(models.IntegerChoices):
        FIRST = 1, 'Grade 1'
        SECOND = 2, 'Grade 2'
        THIRD = 3, 'Grade 3'
        FOURTH = 4, 'Grade 4'
        FIFTH = 5, 'Grade 5'
        SIXTH = 6, 'Grade 6'
        SEVENTH = 7, 'Grade 7'
        EIGHTH = 8, 'Grade 8'
        NINTH = 9, 'Grade 9'
        TENTH = 10, 'Grade 10'
        ELEVENTH = 11, 'Grade 11'
        TWELFTH = 12, 'Grade 12'

    class Gender(models.TextChoices):
        FEMALE = 'F', 'Female'
        MALE = 'M', 'Male'

    student_id = models.CharField(max_length=32, unique=True)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    grade_level = models.PositiveSmallIntegerField(choices=GradeLevel.choices)
    gender = models.CharField(
        max_length=1,
        choices=Gender.choices,
        default=Gender.MALE,
        help_text='Female or male; used for aggregate reporting.',
    )
    enrollment_date = models.DateField(null=True, blank=True)
    guardian_name = models.CharField(max_length=200, blank=True)
    guardian_phone = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    user = models.OneToOneField(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='student_profile',
        help_text='Optional login for the student portal (set by an administrator).',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['last_name', 'first_name']

    def __str__(self):
        return f'{self.last_name}, {self.first_name} ({self.student_id})'

    def get_absolute_url(self):
        return reverse('school:student_detail', kwargs={'pk': self.pk})

    @property
    def full_name(self):
        return f'{self.first_name} {self.last_name}'.strip()


class Subject(models.Model):
    code = models.CharField(max_length=16, unique=True)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f'{self.code} — {self.name}'

    def get_absolute_url(self):
        return reverse('school:subject_detail', kwargs={'pk': self.pk})


class AcademicTerm(models.Model):
    """Semester / grading period within a school year (e.g. 1st Semester / 2nd Semester)."""

    name = models.CharField(max_length=64, help_text='e.g. 1st Semester or 2nd Semester')
    school_year = models.CharField(max_length=32)
    starts_on = models.DateField()
    ends_on = models.DateField()
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_current = models.BooleanField(
        default=False,
        help_text='Only one term per school year should be marked current.',
    )

    class Meta:
        ordering = ['school_year', 'sort_order', 'starts_on']
        unique_together = [('school_year', 'name')]
        verbose_name = 'academic term'

    def __str__(self):
        return f'{self.name} ({self.school_year})'

    def clean(self):
        if self.starts_on and self.ends_on and self.starts_on > self.ends_on:
            raise ValidationError({'ends_on': 'End date must be on or after the start date.'})
        allowed_names = {'1st Semester', '2nd Semester', 'Semester 1', 'Semester 2'}
        if self.name not in allowed_names:
            raise ValidationError({'name': 'An academic year contains only Semester 1 and Semester 2.'})
        semantic_order = 1 if self.name in {'1st Semester', 'Semester 1'} else 2
        if self.sort_order != semantic_order:
            raise ValidationError({'sort_order': 'Semester 1 must have order 1 and Semester 2 order 2.'})
        if self.school_year and AcademicTerm.objects.filter(
            school_year=self.school_year, sort_order=semantic_order
        ).exclude(pk=self.pk).exists():
            raise ValidationError({'name': 'This semester already exists for the academic year.'})
        if self.school_year and AcademicTerm.objects.filter(school_year=self.school_year).exclude(pk=self.pk).count() >= 2:
            raise ValidationError({'school_year': 'An academic year can contain exactly two semesters.'})

    def save(self, *args, **kwargs):
        with transaction.atomic():
            super().save(*args, **kwargs)
            if self.is_current:
                AcademicTerm.objects.filter(school_year=self.school_year, is_current=True).exclude(
                    pk=self.pk
                ).update(is_current=False)


class AssessmentType(models.Model):
    """Configurable assessment categories (assignment, quiz, final, etc.)."""

    name = models.CharField(max_length=64, unique=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'name']
        verbose_name = 'assessment type'
        verbose_name_plural = 'assessment types'

    def __str__(self):
        return self.name


class ClassSection(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='sections')
    teacher = models.ForeignKey(TeacherProfile, on_delete=models.PROTECT, related_name='sections')
    name = models.CharField(max_length=200, help_text='e.g. Algebra I — Period 3')
    homeroom_section = models.CharField(
        max_length=16,
        blank=True,
        help_text='Optional class group label, e.g. 1A, 5B, 10C (Grades 1–12 sections).',
    )
    room = models.CharField(max_length=32, blank=True)
    period = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    school_year = models.CharField(max_length=32, help_text='e.g. 2025–2026')
    max_students = models.PositiveIntegerField(default=35)

    class Meta:
        ordering = ['school_year', 'subject__code', 'name']
        verbose_name = 'class section'
        verbose_name_plural = 'class sections'

    def __str__(self):
        return f'{self.name} ({self.school_year})'

    def get_absolute_url(self):
        return reverse('school:section_detail', kwargs={'pk': self.pk})

    def clean(self):
        if self.max_students is not None and self.max_students < 1:
            raise ValidationError({'max_students': 'Maximum students must be at least 1.'})
        if self.teacher_id and self.school_year and self.period is not None:
            conflict = (
                ClassSection.objects.filter(
                    teacher_id=self.teacher_id,
                    school_year=self.school_year,
                    period=self.period,
                )
                .exclude(pk=self.pk)
                .exists()
            )
            if conflict:
                raise ValidationError(
                    {'period': 'This teacher already has a class scheduled in that period and school year.'}
                )


class Enrollment(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='enrollments')
    section = models.ForeignKey(ClassSection, on_delete=models.CASCADE, related_name='enrollments')
    enrolled_on = models.DateField(auto_now_add=True)

    class Meta:
        unique_together = [('student', 'section')]
        ordering = ['student__last_name', 'student__first_name']

    def __str__(self):
        return f'{self.student} in {self.section}'


class StudentGroupType(models.Model):
    """Taxonomy for student groups (clubs, sports, advisory, intervention, etc.)."""

    name = models.CharField(max_length=64, unique=True)
    description = models.TextField(blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'name']
        verbose_name = 'student group type'
        verbose_name_plural = 'student group types'

    def __str__(self):
        return self.name


class StudentGroup(models.Model):
    """Named cohort of students within a school year, classified by a group type."""

    name = models.CharField(max_length=200)
    group_type = models.ForeignKey(
        StudentGroupType,
        on_delete=models.PROTECT,
        related_name='groups',
    )
    school_year = models.CharField(max_length=32, help_text='e.g. 2025–2026')
    students = models.ManyToManyField(Student, blank=True, related_name='student_groups')
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['school_year', 'group_type__sort_order', 'name']
        unique_together = [('group_type', 'school_year', 'name')]

    def __str__(self):
        return f'{self.name} ({self.group_type} · {self.school_year})'

    def get_absolute_url(self):
        return reverse('school:student_group_detail', kwargs={'pk': self.pk})


class SchoolCalendarEvent(models.Model):
    """School-wide dates shown on staff and/or student dashboards."""

    class Audience(models.TextChoices):
        STAFF = 'staff', 'Staff & administrators'
        STUDENTS = 'students', 'Students'
        EVERYONE = 'all', 'Everyone'

    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    event_date = models.DateField()
    audience = models.CharField(
        max_length=10,
        choices=Audience.choices,
        default=Audience.EVERYONE,
    )
    created_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='calendar_events',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['event_date', 'title']
        verbose_name = 'calendar event'

    def __str__(self):
        return f'{self.event_date}: {self.title}'


class Assignment(models.Model):
    section = models.ForeignKey(ClassSection, on_delete=models.CASCADE, related_name='assignments')
    assessment_type = models.ForeignKey(
        AssessmentType,
        on_delete=models.PROTECT,
        related_name='assignments',
    )
    term = models.ForeignKey(
        AcademicTerm,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assignments',
        help_text='Leave blank for year-long work, or select 1st Semester / 2nd Semester.',
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    handout = models.FileField(
        upload_to='assignment_handouts/%Y/%m/',
        blank=True,
        help_text='Optional file (worksheet, rubric, etc.) for students to download.',
    )
    max_points = models.DecimalField(max_digits=6, decimal_places=2, default=100)
    due_date = models.DateField(null=True, blank=True)
    grades_published = models.BooleanField(
        default=True,
        help_text='When off, students only see “Pending” until you publish results.',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-due_date', '-created_at']

    def __str__(self):
        return f'{self.title} ({self.section})'

    def clean(self):
        if self.max_points is not None and self.max_points <= 0:
            raise ValidationError({'max_points': 'Maximum points must be greater than zero.'})
        if self.term_id and self.section_id and self.term.school_year != self.section.school_year:
            raise ValidationError({'term': 'Selected term must belong to this section’s school year.'})


class Announcement(models.Model):
    class Visibility(models.TextChoices):
        ALL_STAFF = 'staff', 'All staff'
        ADMIN_ONLY = 'admin', 'Administrators only'

    title = models.CharField(max_length=200)
    body = models.TextField()
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name='announcements')
    visibility = models.CharField(
        max_length=10,
        choices=Visibility.choices,
        default=Visibility.ALL_STAFF,
    )
    pinned = models.BooleanField(default=False)
    visible_to_students = models.BooleanField(
        default=False,
        help_text='Also show this post to students on their portal.',
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-pinned', '-created_at']

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('school:announcement_detail', kwargs={'pk': self.pk})

    def clean(self):
        if self.visibility == self.Visibility.ADMIN_ONLY and self.visible_to_students:
            raise ValidationError(
                {'visible_to_students': 'Administrator-only announcements cannot be visible to students.'}
            )


class DisciplineRecord(models.Model):
    class Category(models.TextChoices):
        CONDUCT = 'conduct', 'Conduct'
        ACADEMIC = 'academic', 'Academic integrity'
        SAFETY = 'safety', 'Safety'
        ATTENDANCE = 'attendance', 'Attendance / truancy'
        OTHER = 'other', 'Other'

    class Severity(models.TextChoices):
        LOW = 'low', 'Low'
        MODERATE = 'mod', 'Moderate'
        HIGH = 'high', 'High'
        CRITICAL = 'crit', 'Critical'

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='discipline_records')
    related_section = models.ForeignKey(
        ClassSection,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='discipline_records',
    )
    occurred_on = models.DateField()
    category = models.CharField(max_length=20, choices=Category.choices)
    severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.MODERATE)
    title = models.CharField(max_length=200)
    narrative = models.TextField()
    action_taken = models.TextField(blank=True)
    resolved = models.BooleanField(default=False)
    recorded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='recorded_incidents')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-occurred_on', '-created_at']

    def __str__(self):
        return f'{self.student} — {self.title} ({self.occurred_on})'

    def get_absolute_url(self):
        return reverse('school:incident_detail', kwargs={'pk': self.pk})

    def clean(self):
        if (
            self.student_id
            and self.related_section_id
            and not Enrollment.objects.filter(
                student_id=self.student_id, section_id=self.related_section_id
            ).exists()
        ):
            raise ValidationError(
                {'related_section': 'The selected student is not enrolled in that class section.'}
            )


class Grade(models.Model):
    class StudentAcknowledgment(models.TextChoices):
        PENDING = 'pending', 'Pending review'
        ACCEPTED = 'accepted', 'Accepted'
        REJECTED = 'rejected', 'Rejected'

    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='grades')
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='grade_rows')
    points = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    comment = models.CharField(max_length=500, blank=True)
    student_acknowledgment = models.CharField(
        max_length=16,
        choices=StudentAcknowledgment.choices,
        default=StudentAcknowledgment.PENDING,
        help_text='Student accepts or rejects the published mark; rejecting notifies the teacher.',
    )
    student_comment_to_teacher = models.TextField(
        blank=True,
        help_text='Optional note from the student to the teacher about this mark.',
    )
    responded_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('enrollment', 'assignment')]

    def clean(self):
        if self.points is not None and self.points < 0:
            raise ValidationError({'points': 'Points cannot be negative.'})
        if self.enrollment_id and self.assignment_id:
            en = self.enrollment
            asg = self.assignment
            if en.section_id != asg.section_id:
                raise ValidationError('The student enrollment is not in this assignment’s class section.')

    def __str__(self):
        return f'{self.enrollment.student} — {self.assignment.title}: {self.points}'


class GradeFeedbackNotification(models.Model):
    """In-app alert for teachers when a student comments on or rejects a grade."""

    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='grade_feedback_notifications',
    )
    grade = models.ForeignKey(
        Grade,
        on_delete=models.CASCADE,
        related_name='feedback_notifications',
    )
    is_rejection = models.BooleanField(default=False)
    student_message = models.TextField(blank=True)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'To {self.recipient}: grade {self.grade_id}'


class AttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = 'P', 'Present'
        ABSENT = 'A', 'Absent'
        TARDY = 'T', 'Tardy'
        EXCUSED = 'E', 'Excused'

    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='attendance')
    date = models.DateField()
    status = models.CharField(max_length=1, choices=Status.choices, default=Status.PRESENT)
    note = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='attendance_records_recorded',
        help_text='Teacher (or staff) who saved this mark.',
    )

    class Meta:
        unique_together = [('enrollment', 'date')]
        ordering = ['-date', 'enrollment__student__last_name']

    def __str__(self):
        return f'{self.date} {self.enrollment.student} {self.get_status_display()}'


class AcademicClass(models.Model):
    """A grade and homeroom section offered for one complete academic year."""

    grade_level = models.PositiveSmallIntegerField(choices=Student.GradeLevel.choices)
    section_code = models.CharField(max_length=64, help_text='Any section label, for example A, Blue, or Advanced.')
    school_year = models.CharField(max_length=32)
    max_students = models.PositiveIntegerField(default=35)
    is_active = models.BooleanField(default=True, help_text='Clear this to archive the class while preserving its academic history.')

    class Meta:
        ordering = ['school_year', 'grade_level', 'section_code']
        constraints = [models.UniqueConstraint(
            fields=['school_year', 'grade_level', 'section_code'], name='unique_academic_class_year_grade_section'
        )]

    def __str__(self):
        return f'Grade {self.grade_level}{self.section_code} ({self.school_year})'

    def clean(self):
        self.section_code = self.section_code.strip()
        duplicate = AcademicClass.objects.filter(
            school_year=self.school_year,
            grade_level=self.grade_level,
            section_code__iexact=self.section_code,
        ).exclude(pk=self.pk)
        if self.section_code and duplicate.exists():
            raise ValidationError({'section_code': 'A section with this name already exists for this grade and academic year.'})
        if self.pk:
            previous = AcademicClass.objects.filter(pk=self.pk).first()
            if previous and (
                previous.school_year != self.school_year
                or previous.grade_level != self.grade_level
                or previous.section_code != self.section_code
            ) and self.timetable_versions.filter(state=TimetableVersion.State.PUBLISHED).exists():
                raise ValidationError('A class with published timetable history cannot change its year, grade, or section code.')
        if not self.is_active and self.pk and self.enrollments.filter(status=AnnualEnrollment.Status.ACTIVE).exists():
            raise ValidationError({'is_active': 'Move active students to another class or update their enrollment status before archiving this class.'})


class ClassSubject(models.Model):
    """Subject offering fixed to a particular year's class, preserving history."""

    academic_class = models.ForeignKey(AcademicClass, on_delete=models.PROTECT, related_name='class_subjects')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='class_subjects')
    teacher = models.ForeignKey(TeacherProfile, on_delete=models.PROTECT, related_name='class_subjects')

    class Meta:
        ordering = ['subject__code']
        constraints = [models.UniqueConstraint(fields=['academic_class', 'subject'], name='unique_subject_per_academic_class')]

    def clean(self):
        if self.pk and ClassSubject.objects.filter(pk=self.pk).exists():
            previous = ClassSubject.objects.get(pk=self.pk)
            if (previous.academic_class_id != self.academic_class_id or previous.subject_id != self.subject_id) and self.assessment_rules.exists():
                raise ValidationError('A class subject with assessment history cannot be moved or replaced.')

    def __str__(self):
        return f'{self.academic_class}: {self.subject}'


class AnnualEnrollment(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        PROMOTED = 'promoted', 'Promoted'
        REPEATING = 'repeating', 'Repeating'
        WITHDRAWN = 'withdrawn', 'Withdrawn'
        TRANSFERRED = 'transferred', 'Transferred'

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name='annual_enrollments')
    academic_class = models.ForeignKey(AcademicClass, on_delete=models.PROTECT, related_name='enrollments')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    enrolled_on = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ['student__last_name', 'student__first_name']
        constraints = [models.UniqueConstraint(fields=['student', 'academic_class'], name='unique_student_in_academic_class')]

    def __str__(self):
        return f'{self.student} in {self.academic_class}'

    def clean(self):
        if self.student_id and self.academic_class_id and self.student.grade_level != self.academic_class.grade_level:
            raise ValidationError({'academic_class': 'The class grade must match the student grade.'})
        if self.academic_class_id and not self.academic_class.is_active and self.status == self.Status.ACTIVE:
            raise ValidationError({'academic_class': 'New active enrollments cannot be added to an archived class.'})
        if self.student_id and self.academic_class_id:
            duplicates = AnnualEnrollment.objects.filter(
                student_id=self.student_id,
                academic_class__school_year=self.academic_class.school_year,
                status=self.Status.ACTIVE,
            ).exclude(pk=self.pk)
            if duplicates.exists():
                raise ValidationError({'academic_class': 'This student already has an enrollment for that academic year.'})
            if self.status == self.Status.ACTIVE:
                class_enrollment_count = AnnualEnrollment.objects.filter(
                    academic_class_id=self.academic_class_id,
                    status=self.Status.ACTIVE,
                ).exclude(pk=self.pk).count()
                if class_enrollment_count >= self.academic_class.max_students:
                    raise ValidationError({'academic_class': 'This academic class has reached its maximum capacity.'})


class AssessmentRule(models.Model):
    """Maximum points for one assessment type in a class subject and semester."""

    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='assessment_rules')
    term = models.ForeignKey(AcademicTerm, on_delete=models.PROTECT, related_name='assessment_rules')
    assessment_type = models.ForeignKey(AssessmentType, on_delete=models.PROTECT, related_name='assessment_rules')
    max_points = models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(0.01)])

    class Meta:
        ordering = ['term__sort_order', 'assessment_type__sort_order']
        constraints = [models.UniqueConstraint(fields=['class_subject', 'term', 'assessment_type'], name='unique_assessment_rule_per_subject_term_type')]

    def __str__(self):
        return f'{self.class_subject} · {self.term} · {self.assessment_type} / {self.max_points}'

    def clean(self):
        if self.class_subject_id and self.term_id and self.class_subject.academic_class.school_year != self.term.school_year:
            raise ValidationError({'term': 'The semester must belong to the class academic year.'})


class AssessmentMark(models.Model):
    enrollment = models.ForeignKey(AnnualEnrollment, on_delete=models.PROTECT, related_name='marks')
    assessment_rule = models.ForeignKey(AssessmentRule, on_delete=models.PROTECT, related_name='marks')
    points = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    is_finalized = models.BooleanField(default=False, help_text='Only finalized marks are used for official result generation.')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['assessment_rule__term__sort_order', 'assessment_rule__assessment_type__sort_order']
        constraints = [models.UniqueConstraint(fields=['enrollment', 'assessment_rule'], name='unique_mark_per_enrollment_assessment')]

    def clean(self):
        if self.enrollment_id and self.assessment_rule_id:
            enrollment, rule = self.enrollment, self.assessment_rule
            if enrollment.academic_class_id != rule.class_subject.academic_class_id:
                raise ValidationError('The mark assessment must belong to the student’s enrolled class.')
        if self.points is not None and self.assessment_rule_id and self.points > self.assessment_rule.max_points:
            raise ValidationError({'points': 'Mark cannot exceed the configured maximum.'})
        if self.points is not None and self.points < 0:
            raise ValidationError({'points': 'Mark cannot be negative.'})


class StudentSemesterReview(models.Model):
    """A student's acknowledgement of submitted marks for one course and semester."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Awaiting student review'
        ACCEPTED = 'accepted', 'Accepted'
        CORRECTION = 'correction', 'Correction requested'

    enrollment = models.ForeignKey(AnnualEnrollment, on_delete=models.CASCADE, related_name='semester_reviews')
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='student_reviews')
    term = models.ForeignKey(AcademicTerm, on_delete=models.PROTECT, related_name='student_reviews')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    student_note = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['term__sort_order', 'class_subject__subject__name']
        constraints = [models.UniqueConstraint(fields=['enrollment', 'class_subject', 'term'], name='unique_student_semester_review')]

    def clean(self):
        if self.enrollment_id and self.class_subject_id and self.enrollment.academic_class_id != self.class_subject.academic_class_id:
            raise ValidationError('The reviewed subject must belong to the student’s enrolled class.')
        if self.term_id and self.class_subject_id and self.term.school_year != self.class_subject.academic_class.school_year:
            raise ValidationError({'term': 'The semester must belong to the subject class academic year.'})


class PromotionRule(models.Model):
    """Configurable annual promotion thresholds."""

    school_year = models.CharField(max_length=32, unique=True)
    minimum_annual_average = models.DecimalField(
        max_digits=5, decimal_places=2, default=50,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    minimum_subject_average = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    maximum_failed_subjects = models.PositiveSmallIntegerField(default=0)

    def __str__(self):
        return f'Promotion rules ({self.school_year})'


class OfficialResultRoster(models.Model):
    """Immutable, administrator-generated snapshot of one class result roster."""

    class ResultType(models.TextChoices):
        SEMESTER = 'semester', 'Semester result'
        ANNUAL = 'annual', 'Annual result'

    academic_class = models.ForeignKey(AcademicClass, on_delete=models.PROTECT, related_name='official_result_rosters')
    result_type = models.CharField(max_length=12, choices=ResultType.choices)
    term = models.ForeignKey(AcademicTerm, null=True, blank=True, on_delete=models.PROTECT, related_name='official_result_rosters')
    version = models.PositiveIntegerField()
    generated_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='generated_result_rosters')
    generated_at = models.DateTimeField(auto_now_add=True)
    published = models.BooleanField(default=True)

    class Meta:
        ordering = ['-generated_at', '-version']
        constraints = [
            models.UniqueConstraint(fields=['academic_class', 'result_type', 'term', 'version'], condition=models.Q(term__isnull=False), name='unique_official_result_roster_term_version'),
            models.UniqueConstraint(fields=['academic_class', 'result_type', 'version'], condition=models.Q(term__isnull=True), name='unique_official_result_roster_annual_version'),
        ]

    def __str__(self):
        label = self.term.name if self.term_id else 'Annual'
        return f'{self.academic_class} · {label} · v{self.version}'


class OfficialStudentResult(models.Model):
    """Saved student-level result data belonging to an immutable roster version."""

    roster = models.ForeignKey(OfficialResultRoster, on_delete=models.PROTECT, related_name='student_results')
    enrollment = models.ForeignKey(AnnualEnrollment, on_delete=models.PROTECT, related_name='official_results')
    overall_average = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=16, blank=True)
    subject_results = models.JSONField(default=list)

    class Meta:
        ordering = ['enrollment__student__last_name', 'enrollment__student__first_name']
        constraints = [models.UniqueConstraint(fields=['roster', 'enrollment'], name='unique_student_result_per_roster')]


class AnnualLearningTask(models.Model):
    """Homework or assignment published to the students of one class subject."""

    class Kind(models.TextChoices):
        ASSIGNMENT = 'assignment', 'Assignment'
        HOMEWORK = 'homework', 'Homework'

    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='learning_tasks')
    term = models.ForeignKey(AcademicTerm, null=True, blank=True, on_delete=models.PROTECT, related_name='learning_tasks')
    assessment_rule = models.ForeignKey(AssessmentRule, null=True, blank=True, on_delete=models.PROTECT, related_name='learning_tasks')
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='learning_tasks')
    kind = models.CharField(max_length=16, choices=Kind.choices)
    title = models.CharField(max_length=200)
    topic = models.CharField(max_length=200, blank=True)
    textbook = models.CharField(max_length=200, blank=True)
    pages = models.CharField(max_length=64, blank=True, help_text='Page number or range, e.g. 45–47.')
    instructions = models.TextField(blank=True)
    attachment = models.FileField(upload_to='learning_tasks/%Y/%m/', blank=True)
    assigned_on = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    max_points = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    published = models.BooleanField(default=False)
    allow_submission = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-assigned_on', '-created_at']

    def __str__(self):
        return f'{self.get_kind_display()}: {self.title} ({self.class_subject})'

    def clean(self):
        if self.term_id and self.class_subject_id and self.term.school_year != self.class_subject.academic_class.school_year:
            raise ValidationError({'term': 'The semester must belong to the class academic year.'})
        if self.assessment_rule_id and self.class_subject_id and self.assessment_rule.class_subject_id != self.class_subject_id:
            raise ValidationError({'assessment_rule': 'The assessment rule must belong to this class subject.'})
        if self.max_points is not None and self.max_points <= 0:
            raise ValidationError({'max_points': 'Maximum marks must be greater than zero.'})
        if self.due_date and self.assigned_on and self.due_date < self.assigned_on:
            raise ValidationError({'due_date': 'Deadline must be on or after the assigned date.'})


class LearningTaskSubmission(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = 'submitted', 'Submitted'
        COMPLETED = 'completed', 'Completed'

    task = models.ForeignKey(AnnualLearningTask, on_delete=models.PROTECT, related_name='submissions')
    enrollment = models.ForeignKey(AnnualEnrollment, on_delete=models.PROTECT, related_name='task_submissions')
    text_response = models.TextField(blank=True)
    attachment = models.FileField(upload_to='task_submissions/%Y/%m/', blank=True)
    submitted_at = models.DateTimeField(auto_now=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUBMITTED)
    points = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)

    class Meta:
        ordering = ['-submitted_at']
        constraints = [models.UniqueConstraint(fields=['task', 'enrollment'], name='unique_submission_per_task_enrollment')]

    def __str__(self):
        return f'{self.enrollment.student} · {self.task.title}'

    def clean(self):
        if self.task_id and self.enrollment_id:
            if self.task.class_subject.academic_class_id != self.enrollment.academic_class_id:
                raise ValidationError('This task is not assigned to the student’s enrolled class.')
        if self.points is not None and self.task_id and self.task.max_points and self.points > self.task.max_points:
            raise ValidationError({'points': 'Mark cannot exceed the task maximum.'})
        if self.points is not None and self.points < 0:
            raise ValidationError({'points': 'Mark cannot be negative.'})


class StudentTaskNotification(models.Model):
    class Kind(models.TextChoices):
        PUBLISHED = 'published', 'New task'
        DEADLINE = 'deadline', 'Deadline approaching'
        GRADED = 'graded', 'Submission graded'

    enrollment = models.ForeignKey(AnnualEnrollment, on_delete=models.CASCADE, related_name='task_notifications')
    task = models.ForeignKey(AnnualLearningTask, on_delete=models.CASCADE, related_name='notifications')
    kind = models.CharField(max_length=16, choices=Kind.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        constraints = [models.UniqueConstraint(fields=['enrollment', 'task', 'kind'], name='unique_task_notice_per_enrollment_kind')]

    def __str__(self):
        return f'{self.get_kind_display()}: {self.task.title} · {self.enrollment.student}'


class AttendanceSession(models.Model):
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='attendance_sessions')
    term = models.ForeignKey(AcademicTerm, on_delete=models.PROTECT, related_name='attendance_sessions')
    session_date = models.DateField()
    period = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(12)])
    recorded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='attendance_sessions_recorded')
    finalized = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-session_date', 'period']
        constraints = [models.UniqueConstraint(fields=['class_subject', 'session_date', 'period'], name='unique_subject_class_session_day_period')]

    def clean(self):
        if self.class_subject_id and self.term_id and self.class_subject.academic_class.school_year != self.term.school_year:
            raise ValidationError({'term': 'The semester must belong to the class academic year.'})
        if self.term_id and self.session_date and not (self.term.starts_on <= self.session_date <= self.term.ends_on):
            raise ValidationError({'session_date': 'The date must fall within the selected semester.'})

    def __str__(self):
        return f'{self.class_subject} · {self.session_date}' + (f' · Period {self.period}' if self.period else '')


class AnnualAttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = 'P', 'Present'
        ABSENT = 'A', 'Absent'
        LATE = 'L', 'Late'
        EXCUSED = 'E', 'Excused'

    class Reason(models.TextChoices):
        SICK = 'sick', 'Sick'
        FAMILY = 'family', 'Family emergency'
        PERSONAL = 'personal', 'Personal reasons'
        TRANSPORT = 'transport', 'Transportation problems'
        OTHER = 'other', 'Other'

    session = models.ForeignKey(AttendanceSession, on_delete=models.PROTECT, related_name='records')
    enrollment = models.ForeignKey(AnnualEnrollment, on_delete=models.PROTECT, related_name='attendance_records')
    status = models.CharField(max_length=1, choices=Status.choices, default=Status.PRESENT)
    reason = models.CharField(max_length=20, choices=Reason.choices, blank=True)
    custom_reason = models.CharField(max_length=200, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    recorded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='annual_attendance_recorded')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-session__session_date', 'enrollment__student__last_name']
        constraints = [models.UniqueConstraint(fields=['session', 'enrollment'], name='unique_attendance_per_enrollment_session')]

    def clean(self):
        if self.session_id and self.enrollment_id and self.session.class_subject.academic_class_id != self.enrollment.academic_class_id:
            raise ValidationError('The student must be enrolled in the session’s academic class.')

    @property
    def reason_display(self):
        return self.custom_reason or self.get_reason_display() or 'Reason not provided'


class AttendanceCorrection(models.Model):
    attendance = models.ForeignKey(AnnualAttendanceRecord, on_delete=models.PROTECT, related_name='corrections')
    old_status = models.CharField(max_length=1, choices=AnnualAttendanceRecord.Status.choices)
    old_reason = models.CharField(max_length=20, blank=True)
    old_custom_reason = models.CharField(max_length=200, blank=True)
    old_notes = models.CharField(max_length=500, blank=True)
    corrected_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='attendance_corrections')
    corrected_at = models.DateTimeField(auto_now_add=True)


class AttendancePolicy(models.Model):
    school_year = models.CharField(max_length=32, unique=True)
    exclude_excused = models.BooleanField(default=True)
    exclude_late = models.BooleanField(default=False)

    def __str__(self):
        return f'Attendance policy ({self.school_year})'


class AttendanceAlert(models.Model):
    class Kind(models.TextChoices):
        ABSENT = 'absent', 'Marked absent'
        LATE = 'late', 'Marked late'
        CORRECTED = 'corrected', 'Attendance corrected'

    attendance = models.ForeignKey(AnnualAttendanceRecord, on_delete=models.CASCADE, related_name='alerts')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='attendance_alerts')
    kind = models.CharField(max_length=16, choices=Kind.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)


class SchoolPeriod(models.Model):
    """The school's configurable active bell schedule, copied into each timetable version."""

    class Kind(models.TextChoices):
        TEACHING = 'teaching', 'Teaching'
        BREAK = 'break', 'Break'
        LUNCH = 'lunch', 'Lunch'
        ASSEMBLY = 'assembly', 'Assembly'

    name = models.CharField(max_length=48)
    starts_at = models.TimeField()
    ends_at = models.TimeField()
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.TEACHING)
    display_order = models.PositiveSmallIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['display_order', 'starts_at']
        constraints = [models.UniqueConstraint(fields=['name'], condition=models.Q(is_active=True), name='unique_active_school_period_name')]

    def __str__(self):
        return f'{self.name} · {self.starts_at:%H:%M}–{self.ends_at:%H:%M}'

    def clean(self):
        errors = {}
        if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
            errors['ends_at'] = 'End time must be after start time.'
        if self.is_active and self.starts_at and self.ends_at:
            for other in SchoolPeriod.objects.filter(is_active=True).exclude(pk=self.pk):
                if self.starts_at < other.ends_at and self.ends_at > other.starts_at:
                    errors['starts_at'] = f'This time overlaps {other.name} ({other.starts_at:%H:%M}–{other.ends_at:%H:%M}).'
                    break
        if errors:
            raise ValidationError(errors)


class TimetableVersion(models.Model):
    class State(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        PUBLISHED = 'published', 'Published'

    academic_class = models.ForeignKey(AcademicClass, on_delete=models.PROTECT, related_name='timetable_versions')
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    state = models.CharField(max_length=12, choices=State.choices, default=State.DRAFT)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='created_timetable_versions')
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-effective_from', '-created_at']

    def __str__(self):
        return f'{self.academic_class} · {self.effective_from} ({self.get_state_display()})'

    def clean(self):
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError({'effective_to': 'End date must be on or after the start date.'})
        if self.state == self.State.PUBLISHED and self.academic_class_id and self.effective_from:
            for other in TimetableVersion.objects.filter(
                academic_class_id=self.academic_class_id, state=self.State.PUBLISHED
            ).exclude(pk=self.pk):
                if _timetable_dates_overlap(self, other):
                    raise ValidationError('This class already has a published timetable version covering these dates. Set non-overlapping effective dates first.')


class TimetableVersionPeriod(models.Model):
    """Immutable period snapshot belonging to a timetable version."""

    class Kind(models.TextChoices):
        TEACHING = 'teaching', 'Teaching'
        BREAK = 'break', 'Break'
        LUNCH = 'lunch', 'Lunch'
        ASSEMBLY = 'assembly', 'Assembly'

    version = models.ForeignKey(TimetableVersion, on_delete=models.CASCADE, related_name='periods')
    name = models.CharField(max_length=48)
    starts_at = models.TimeField()
    ends_at = models.TimeField()
    kind = models.CharField(max_length=16, choices=Kind.choices)
    display_order = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ['display_order', 'starts_at']
        constraints = [models.UniqueConstraint(fields=['version', 'display_order'], name='unique_timetable_period_order')]

    def __str__(self):
        return f'{self.name} · {self.starts_at:%H:%M}–{self.ends_at:%H:%M}'


class TimetableEntry(models.Model):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, 'Monday'
        TUESDAY = 1, 'Tuesday'
        WEDNESDAY = 2, 'Wednesday'
        THURSDAY = 3, 'Thursday'
        FRIDAY = 4, 'Friday'
        SATURDAY = 5, 'Saturday'
        SUNDAY = 6, 'Sunday'

    version = models.ForeignKey(TimetableVersion, on_delete=models.CASCADE, related_name='entries')
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    period = models.ForeignKey(TimetableVersionPeriod, on_delete=models.PROTECT, related_name='entries')
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name='timetable_entries')
    teacher = models.ForeignKey(TeacherProfile, on_delete=models.PROTECT, related_name='timetable_entries')
    subject_code_snapshot = models.CharField(max_length=16, blank=True)
    subject_name_snapshot = models.CharField(max_length=200, blank=True)
    teacher_name_snapshot = models.CharField(max_length=256, blank=True)
    room = models.CharField(max_length=48, blank=True)

    class Meta:
        ordering = ['weekday', 'period__display_order', 'period__starts_at']
        constraints = [models.UniqueConstraint(fields=['version', 'weekday', 'period'], name='unique_timetable_class_slot')]

    @property
    def teacher_label(self):
        return self.teacher_name_snapshot or str(self.teacher)

    @property
    def subject_label(self):
        return self.subject_name_snapshot or self.class_subject.subject.name

    def save(self, *args, **kwargs):
        if self.class_subject_id:
            if not self.teacher_id:
                self.teacher_id = self.class_subject.teacher_id
            if not self.subject_code_snapshot:
                self.subject_code_snapshot = self.class_subject.subject.code
            if not self.subject_name_snapshot:
                self.subject_name_snapshot = self.class_subject.subject.name
            if not self.teacher_name_snapshot:
                self.teacher_name_snapshot = str(self.teacher)
        super().save(*args, **kwargs)

    def clean(self):
        errors = {}
        if self.class_subject_id and not self.teacher_id:
            self.teacher = self.class_subject.teacher
        if self.version_id and self.period_id and self.period.version_id != self.version_id:
            errors['period'] = 'Select a period from this timetable version.'
        if self.version_id and self.class_subject_id and self.class_subject.academic_class_id != self.version.academic_class_id:
            errors['class_subject'] = 'The subject and teacher must be assigned to this class.'
        if self.class_subject_id and self.teacher_id and self.teacher_id != self.class_subject.teacher_id:
            errors['class_subject'] = 'The selected teacher must match the class subject assignment.'
        if self.period_id and self.period.kind != TimetableVersionPeriod.Kind.TEACHING:
            errors['period'] = 'Lessons can only be assigned to teaching periods.'
        if errors:
            raise ValidationError(errors)
        if not (self.version_id and self.period_id and self.class_subject_id):
            return

        same_version = TimetableEntry.objects.filter(version=self.version, weekday=self.weekday).exclude(pk=self.pk)
        overlapping = [entry for entry in same_version.select_related('period') if _periods_overlap(self.period, entry.period)]
        if overlapping:
            raise ValidationError({'period': f'This class already has a lesson during {overlapping[0].period}.'})

        candidates = TimetableEntry.objects.filter(
            weekday=self.weekday,
            period__starts_at__lt=self.period.ends_at,
            period__ends_at__gt=self.period.starts_at,
            version__state=TimetableVersion.State.PUBLISHED,
        ).exclude(version=self.version).select_related('version', 'period', 'class_subject__teacher')
        for other in candidates:
            if not _timetable_dates_overlap(self.version, other.version):
                continue
            if other.teacher_id == self.teacher_id:
                raise ValidationError({'class_subject': f'{self.teacher} is already teaching {other.class_subject.academic_class} at this time.'})
            if self.room and other.room and self.room.casefold() == other.room.casefold():
                raise ValidationError({'room': f'{self.room} is already assigned to {other.class_subject.academic_class} at this time.'})


def _periods_overlap(left, right):
    return left.starts_at < right.ends_at and left.ends_at > right.starts_at


def _timetable_dates_overlap(left, right):
    left_end = left.effective_to
    right_end = right.effective_to
    return (left_end is None or right.effective_from <= left_end) and (right_end is None or left.effective_from <= right_end)
