from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm

from ..models import TeacherProfile, User
from .common import PW_BASE, input_class, validate_password_pair


class SchoolLoginForm(AuthenticationForm):
    username = forms.CharField(
        label='Username',
        widget=forms.TextInput(
            attrs={
                'class': input_class(),
                'placeholder': 'Username',
                'autocomplete': 'username',
            }
        ),
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': input_class(),
                'placeholder': 'Password',
                'autocomplete': 'current-password',
            }
        ),
    )


class AdminSetPasswordForm(forms.Form):
    """Administrators set a new password for a teacher or student account."""

    next = forms.CharField(required=False, widget=forms.HiddenInput())
    password1 = forms.CharField(
        label='New password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': input_class(),
                'autocomplete': 'new-password',
            }
        ),
    )
    password2 = forms.CharField(
        label='Confirm password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': input_class(),
                'autocomplete': 'new-password',
            }
        ),
    )

    def clean(self):
        data = super().clean()
        validate_password_pair(self, data, user=getattr(self, 'target_user', None))
        return data


class SchoolPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', PW_BASE)
            if isinstance(field.widget, forms.PasswordInput):
                field.widget.attrs.setdefault('autocomplete', 'current-password')
        self.fields['old_password'].widget.attrs['autocomplete'] = 'current-password'
        self.fields['new_password1'].widget.attrs['autocomplete'] = 'new-password'
        self.fields['new_password2'].widget.attrs['autocomplete'] = 'new-password'


class TeacherUserForm(forms.Form):
    username = forms.CharField(
        widget=forms.TextInput(attrs={'class': input_class(), 'autocomplete': 'username'})
    )
    first_name = forms.CharField(widget=forms.TextInput(attrs={'class': input_class()}))
    last_name = forms.CharField(widget=forms.TextInput(attrs={'class': input_class()}))
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={'class': input_class()}))
    password1 = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={'class': input_class(), 'autocomplete': 'new-password'}),
    )
    password2 = forms.CharField(
        label='Confirm password',
        strip=False,
        widget=forms.PasswordInput(attrs={'class': input_class(), 'autocomplete': 'new-password'}),
    )
    employee_id = forms.CharField(widget=forms.TextInput(attrs={'class': input_class()}))
    phone = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': input_class()}))
    department = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': input_class()}))

    def clean_username(self):
        u = self.cleaned_data['username'].strip()
        if User.objects.filter(username=u).exists():
            raise forms.ValidationError('That username is already taken.')
        return u

    def clean_employee_id(self):
        eid = self.cleaned_data['employee_id'].strip()
        if TeacherProfile.objects.filter(employee_id=eid).exists():
            raise forms.ValidationError('That employee ID is already in use.')
        return eid

    def clean(self):
        data = super().clean()
        candidate = User(
            username=data.get('username', ''),
            first_name=data.get('first_name', ''),
            last_name=data.get('last_name', ''),
            email=data.get('email', '') or '',
        )
        validate_password_pair(self, data, user=candidate)
        return data


class TeacherProfileForm(forms.ModelForm):
    class Meta:
        model = TeacherProfile
        fields = ['employee_id', 'phone', 'department']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', input_class())


class TeacherUserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', input_class())


class AdminUserForm(forms.Form):
    """Create a school administrator account (non-superuser)."""

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': input_class(), 'autocomplete': 'username'}),
    )
    first_name = forms.CharField(widget=forms.TextInput(attrs={'class': input_class()}))
    last_name = forms.CharField(widget=forms.TextInput(attrs={'class': input_class()}))
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={'class': input_class()}))
    password1 = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={'class': input_class(), 'autocomplete': 'new-password'}),
    )
    password2 = forms.CharField(
        label='Confirm password',
        strip=False,
        widget=forms.PasswordInput(attrs={'class': input_class(), 'autocomplete': 'new-password'}),
    )

    def clean_username(self):
        u = self.cleaned_data['username'].strip()
        if not u:
            raise forms.ValidationError('Enter a username.')
        if User.objects.filter(username=u).exists():
            raise forms.ValidationError('That username is already taken.')
        return u

    def clean(self):
        data = super().clean()
        candidate = User(
            username=data.get('username', ''),
            first_name=data.get('first_name', ''),
            last_name=data.get('last_name', ''),
            email=data.get('email', '') or '',
        )
        validate_password_pair(self, data, user=candidate)
        return data
