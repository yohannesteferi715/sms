"""Shared Tailwind-oriented widget CSS and validation helpers for school forms."""

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


def input_class():
    """Tailwind component class defined in theme/static_src/src/styles.css."""
    return 'rh-input'


PW_BASE = 'rh-input'

SELECT_CLASS = (
    'w-full rounded-lg border border-slate-200 px-3.5 py-2 shadow-xs '
    'focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 bg-white'
)
CHECKBOX_CLASS = 'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'


def apply_widget_styles(form, *, textarea_min_h='min-h-[100px]', skip_fields=()):
    """Apply consistent Tailwind classes to form widgets without clobbering specialized types."""
    for name, field in form.fields.items():
        if name in skip_fields or not hasattr(field.widget, 'attrs'):
            continue
        widget = field.widget
        if isinstance(widget, forms.CheckboxInput):
            widget.attrs.setdefault('class', CHECKBOX_CLASS)
        elif isinstance(widget, forms.Select) and not isinstance(widget, forms.SelectMultiple):
            widget.attrs['class'] = SELECT_CLASS
        elif isinstance(widget, forms.Textarea):
            widget.attrs.setdefault('class', f'{input_class()} {textarea_min_h}')
        else:
            widget.attrs.setdefault('class', input_class())


def validate_password_pair(form, data, *, p1_field='password1', p2_field='password2', user=None):
    """Ensure password1/password2 match and satisfy Django's AUTH_PASSWORD_VALIDATORS."""
    p1 = data.get(p1_field)
    p2 = data.get(p2_field)
    if p1 and p2 and p1 != p2:
        form.add_error(p2_field, 'The two passwords do not match.')
        return
    if p1:
        try:
            validate_password(p1, user=user)
        except ValidationError as exc:
            form.add_error(p1_field, exc)
