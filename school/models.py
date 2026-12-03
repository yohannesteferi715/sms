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
