"""
School form classes, split by area of use.

Import from ``school.forms`` is unchanged (e.g. ``AssignmentForm``). Submodules:
``auth_forms``, ``student_forms``, ``curriculum_forms``, ``operations_forms``, ``common``.
"""

from .auth_forms import (
    AdminSetPasswordForm,
    AdminUserForm,
    SchoolLoginForm,
    SchoolPasswordChangeForm,
    TeacherProfileForm,
    TeacherUserForm,
    TeacherUserUpdateForm,
)
from .curriculum_forms import AssignmentForm, ClassSectionForm, EnrollmentForm, SubjectForm
from .operations_forms import (
    AcademicTermForm,
    AnnouncementForm,
    AssessmentTypeForm,
    DisciplineRecordForm,
    SchoolCalendarEventForm,
    StudentGroupForm,
    StudentGroupTypeForm,
)
from .student_forms import StudentAdminCreateForm, StudentForm, StudentPortalAccountForm

__all__ = [
    'AcademicTermForm',
    'AdminSetPasswordForm',
    'AdminUserForm',
    'AnnouncementForm',
    'AssessmentTypeForm',
    'AssignmentForm',
    'ClassSectionForm',
    'DisciplineRecordForm',
    'EnrollmentForm',
    'SchoolCalendarEventForm',
    'SchoolLoginForm',
    'SchoolPasswordChangeForm',
    'StudentAdminCreateForm',
    'StudentForm',
    'StudentGroupForm',
    'StudentGroupTypeForm',
    'StudentPortalAccountForm',
    'SubjectForm',
    'TeacherProfileForm',
    'TeacherUserForm',
    'TeacherUserUpdateForm',
]
