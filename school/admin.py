from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import (
    AcademicClass,
    AcademicTerm,
    AnnualLearningTask,
    AnnualEnrollment,
    AnnualAttendanceRecord,
    AttendanceAlert,
    AttendanceCorrection,
    AttendancePolicy,
    AttendanceSession,
    Announcement,
    AssessmentType,
    AssessmentMark,
    AssessmentRule,
    Assignment,
    AttendanceRecord,
    ClassSection,
    ClassSubject,
    DisciplineRecord,
    Enrollment,
    Grade,
    GradeFeedbackNotification,
    LearningTaskSubmission,
    PromotionRule,
    StudentTaskNotification,
    SchoolCalendarEvent,
    Student,
    StudentGroup,
    StudentGroupType,
    Subject,
    TeacherProfile,
    User,
)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'role', 'is_staff', 'is_superuser')
    list_filter = ('role', 'is_staff', 'is_superuser')
    fieldsets = DjangoUserAdmin.fieldsets + (('School', {'fields': ('role',)}),)
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (('School', {'fields': ('role',)}),)


@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'employee_id', 'department', 'phone')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'employee_id')


@admin.register(SchoolCalendarEvent)
class SchoolCalendarEventAdmin(admin.ModelAdmin):
    list_display = ('event_date', 'title', 'audience', 'created_at')
    list_filter = ('audience', 'event_date')


@admin.register(AssessmentType)
class AssessmentTypeAdmin(admin.ModelAdmin):
    list_display = ('name', 'sort_order')
    ordering = ('sort_order', 'name')


@admin.register(AcademicTerm)
class AcademicTermAdmin(admin.ModelAdmin):
    list_display = ('name', 'school_year', 'starts_on', 'ends_on', 'is_current', 'sort_order')
    list_filter = ('school_year', 'is_current')


@admin.register(StudentGroupType)
class StudentGroupTypeAdmin(admin.ModelAdmin):
    list_display = ('name', 'sort_order')
    ordering = ('sort_order', 'name')


@admin.register(StudentGroup)
class StudentGroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'group_type', 'school_year')
    list_filter = ('school_year', 'group_type')
    filter_horizontal = ('students',)
    search_fields = ('name', 'notes')


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'visibility', 'visible_to_students', 'pinned', 'expires_at', 'created_at')
    list_filter = ('visibility', 'visible_to_students', 'pinned')


@admin.register(DisciplineRecord)
class DisciplineRecordAdmin(admin.ModelAdmin):
    list_display = ('title', 'student', 'occurred_on', 'category', 'severity', 'resolved', 'recorded_by')
    list_filter = ('category', 'severity', 'resolved', 'occurred_on')
    search_fields = ('title', 'student__last_name', 'student__first_name', 'student__student_id')


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('student_id', 'last_name', 'first_name', 'grade_level', 'gender', 'email')
    list_filter = ('grade_level', 'gender')
    search_fields = ('student_id', 'first_name', 'last_name', 'email')


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')


class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    extra = 0


@admin.register(ClassSection)
class ClassSectionAdmin(admin.ModelAdmin):
    list_display = ('name', 'subject', 'teacher', 'school_year', 'room', 'period')
    list_filter = ('school_year', 'subject')
    inlines = [EnrollmentInline]


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'section', 'enrolled_on')
    list_filter = ('section__school_year',)


class ClassSubjectInline(admin.TabularInline):
    model = ClassSubject
    extra = 1


@admin.register(AcademicClass)
class AcademicClassAdmin(admin.ModelAdmin):
    list_display = ('school_year', 'grade_level', 'section_code', 'max_students')
    list_filter = ('school_year', 'grade_level')
    inlines = [ClassSubjectInline]


@admin.register(ClassSubject)
class ClassSubjectAdmin(admin.ModelAdmin):
    list_display = ('academic_class', 'subject', 'teacher')
    list_filter = ('academic_class__school_year', 'academic_class__grade_level', 'subject')


@admin.register(AnnualEnrollment)
class AnnualEnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'academic_class', 'status', 'enrolled_on')
    list_filter = ('academic_class__school_year', 'academic_class__grade_level', 'status')
    search_fields = ('student__student_id', 'student__first_name', 'student__last_name')


@admin.register(AssessmentRule)
class AssessmentRuleAdmin(admin.ModelAdmin):
    list_display = ('class_subject', 'term', 'assessment_type', 'max_points')
    list_filter = ('term__school_year', 'term', 'assessment_type')


@admin.register(AssessmentMark)
class AssessmentMarkAdmin(admin.ModelAdmin):
    list_display = ('enrollment', 'assessment_rule', 'points', 'is_finalized', 'updated_at')
    list_filter = ('is_finalized', 'assessment_rule__term', 'assessment_rule__assessment_type')


@admin.register(PromotionRule)
class PromotionRuleAdmin(admin.ModelAdmin):
    list_display = ('school_year', 'minimum_annual_average', 'minimum_subject_average', 'maximum_failed_subjects')


@admin.register(AnnualLearningTask)
class AnnualLearningTaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'kind', 'class_subject', 'assigned_on', 'due_date', 'published')
    list_filter = ('kind', 'published', 'class_subject__academic_class__school_year')


@admin.register(LearningTaskSubmission)
class LearningTaskSubmissionAdmin(admin.ModelAdmin):
    list_display = ('task', 'enrollment', 'status', 'points', 'submitted_at')
    list_filter = ('status', 'task__kind')


@admin.register(StudentTaskNotification)
class StudentTaskNotificationAdmin(admin.ModelAdmin):
    list_display = ('enrollment', 'task', 'kind', 'created_at', 'read')
    list_filter = ('kind', 'read')


@admin.register(AttendanceSession)
class AttendanceSessionAdmin(admin.ModelAdmin):
    list_display = ('class_subject', 'session_date', 'period', 'term', 'finalized', 'recorded_by')
    list_filter = ('term__school_year', 'term', 'finalized')


@admin.register(AnnualAttendanceRecord)
class AnnualAttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ('enrollment', 'session', 'status', 'reason', 'custom_reason')
    list_filter = ('status', 'reason', 'session__term')

    def save_model(self, request, obj, form, change):
        if change:
            old = AnnualAttendanceRecord.objects.get(pk=obj.pk)
            if (old.status, old.reason, old.custom_reason, old.notes) != (obj.status, obj.reason, obj.custom_reason, obj.notes):
                AttendanceCorrection.objects.create(
                    attendance=obj, old_status=old.status, old_reason=old.reason,
                    old_custom_reason=old.custom_reason, old_notes=old.notes, corrected_by=request.user,
                )
                AttendanceAlert.objects.create(attendance=obj, student=obj.enrollment.student, kind=AttendanceAlert.Kind.CORRECTED)
        super().save_model(request, obj, form, change)


admin.site.register(AttendanceCorrection)
admin.site.register(AttendancePolicy)
admin.site.register(AttendanceAlert)


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'section',
        'assessment_type',
        'term',
        'grades_published',
        'max_points',
        'due_date',
    )
    list_filter = ('assessment_type', 'grades_published', 'section__school_year')


@admin.register(Grade)
class GradeAdmin(admin.ModelAdmin):
    list_display = (
        'enrollment',
        'assignment',
        'points',
        'student_acknowledgment',
        'updated_at',
    )


@admin.register(GradeFeedbackNotification)
class GradeFeedbackNotificationAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'recipient', 'is_rejection', 'read', 'grade')
    list_filter = ('read', 'is_rejection')


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ('date', 'enrollment', 'status', 'note')
    list_filter = ('status', 'date')
