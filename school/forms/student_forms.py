from django import forms
from django.utils import timezone

from ..models import AcademicClass, Student, User
from .common import input_class, validate_password_pair


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'enrollment_date': forms.DateInput(attrs={'type': 'date'}),
        }
        fields = [
            'student_id',
            'first_name',
            'last_name',
            'email',
            'gender',
            'date_of_birth',
            'grade_level',
            'enrollment_date',
            'guardian_name',
            'guardian_phone',
            'address',
            'notes',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        base = input_class()
        for name, field in self.fields.items():
            if isinstance(
                field.widget,
                (forms.TextInput, forms.EmailInput, forms.NumberInput, forms.DateInput),
            ):
                field.widget.attrs.setdefault('class', base)
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault('class', base + ' min-h-[100px]')
            if isinstance(field.widget, forms.Select):
                field.widget.attrs.setdefault(
                    'class',
                    base + ' bg-white',
                )


class StudentAdminCreateForm(StudentForm):
    """New students: roster fields plus portal login (only administrators use this form)."""

    student_id = forms.CharField(
        required=False,
        label='Student ID',
        help_text='Leave blank to generate a unique student ID automatically.',
        widget=forms.TextInput(attrs={'class': input_class(), 'placeholder': 'Auto-generated if blank'}),
    )

    academic_class = forms.ModelChoiceField(
        label='Assign to class',
        queryset=AcademicClass.objects.none(),
        required=False,
        help_text='Optional. Select the student’s section for this academic year.',
        widget=forms.Select(attrs={'class': input_class()}),
    )

    portal_username = forms.CharField(
        label='Portal username',
        max_length=150,
        help_text='The student will use this to sign in to the student portal.',
        widget=forms.TextInput(
            attrs={
                'class': input_class(),
                'autocomplete': 'username',
            }
        ),
    )
    password1 = forms.CharField(
        label='Portal password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': input_class(),
                'autocomplete': 'new-password',
            }
        ),
    )
    password2 = forms.CharField(
        label='Confirm portal password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': input_class(),
                'autocomplete': 'new-password',
            }
        ),
    )

    def clean_portal_username(self):
        u = self.cleaned_data['portal_username'].strip()
        if User.objects.filter(username=u).exists():
            raise forms.ValidationError('That username is already taken.')
        return u

    def clean_student_id(self):
        student_id = self.cleaned_data.get('student_id', '').strip()
        if student_id:
            return student_id
        prefix = f'RH-{timezone.localdate().year}-'
        existing = Student.objects.filter(student_id__startswith=prefix).values_list('student_id', flat=True)
        numbers = [
            int(value[len(prefix):])
            for value in existing
            if value[len(prefix):].isdigit()
        ]
        next_number = max(numbers, default=0) + 1
        candidate = f'{prefix}{next_number:05d}'
        while Student.objects.filter(student_id=candidate).exists():
            next_number += 1
            candidate = f'{prefix}{next_number:05d}'
        return candidate

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        classes = AcademicClass.objects.filter(is_active=True).order_by('-school_year', 'grade_level', 'section_code')
        grade = self.data.get('grade_level') if self.is_bound else None
        if grade and str(grade).isdigit():
            classes = classes.filter(grade_level=grade)
        self.fields['academic_class'].queryset = classes
        self.fields['academic_class'].label_from_instance = lambda item: (
            f'Grade {item.grade_level} · {item.section_code} · {item.school_year}'
        )
        self.order_fields([
            'student_id', 'first_name', 'last_name', 'email', 'gender', 'date_of_birth',
            'grade_level', 'academic_class', 'enrollment_date', 'guardian_name',
            'guardian_phone', 'address', 'notes', 'portal_username', 'password1', 'password2',
        ])

    def clean(self):
        data = super().clean()
        academic_class = data.get('academic_class')
        if academic_class and data.get('grade_level') != academic_class.grade_level:
            self.add_error('academic_class', 'Choose a class from the student’s grade.')
        elif academic_class and academic_class.enrollments.filter(status='active').count() >= academic_class.max_students:
            self.add_error('academic_class', 'This class has reached its enrollment capacity.')
        candidate = User(
            username=data.get('portal_username', ''),
            first_name=data.get('first_name', ''),
            last_name=data.get('last_name', ''),
            email=data.get('email', '') or '',
        )
        validate_password_pair(self, data, user=candidate)
        return data


class StudentPortalAccountForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        help_text='The student will use this to sign in.',
        widget=forms.TextInput(attrs={'class': input_class(), 'autocomplete': 'username'}),
    )
    password1 = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={'class': input_class(), 'autocomplete': 'new-password'},
        ),
    )
    password2 = forms.CharField(
        label='Password confirmation',
        strip=False,
        widget=forms.PasswordInput(
            attrs={'class': input_class(), 'autocomplete': 'new-password'},
        ),
    )

    def clean_username(self):
        u = self.cleaned_data['username'].strip()
        if User.objects.filter(username=u).exists():
            raise forms.ValidationError('That username is already in use.')
        return u

    def clean(self):
        data = super().clean()
        candidate = User(username=data.get('username', ''))
        validate_password_pair(self, data, user=candidate)
        return data
