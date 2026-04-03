from django import forms

from ..models import Student, User
from .common import input_class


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

    def clean(self):
        data = super().clean()
        p1, p2 = data.get('password1'), data.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', 'The two passwords do not match.')
        return data


class StudentPortalAccountForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        help_text='The student will use this to sign in.',
        widget=forms.TextInput(attrs={'class': input_class(), 'autocomplete': 'username'}),
    )
    password1 = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(
            attrs={'class': input_class(), 'autocomplete': 'new-password'},
        ),
    )
    password2 = forms.CharField(
        label='Password confirmation',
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
        p1, p2 = data.get('password1'), data.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', 'The two passwords do not match.')
        return data
