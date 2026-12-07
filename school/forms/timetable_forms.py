from django import forms

from ..models import ClassSubject, TimetableSlot
from .common import input_class


class TimetableSlotForm(forms.ModelForm):
    class Meta:
        model = TimetableSlot
        fields = ['weekday', 'period_number', 'kind', 'class_subject', 'room']
        widgets = {
            'period_number': forms.NumberInput(attrs={'min': 1, 'max': 12}),
        }

    def __init__(self, *args, academic_class=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.academic_class = academic_class
        self.fields['kind'].required = False
        self.fields['kind'].empty_label = None
        if academic_class is not None:
            self.fields['class_subject'].queryset = (
                ClassSubject.objects.filter(academic_class=academic_class)
                .select_related('subject', 'teacher__user')
                .order_by('subject__code')
            )
            self.fields['class_subject'].label_from_instance = lambda offering: (
                f'{offering.subject.code} · {offering.subject.name} — {offering.teacher}'
            )
            self.fields['class_subject'].empty_label = '(no subject — type only)'
        else:
            self.fields['class_subject'].queryset = ClassSubject.objects.none()
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', input_class())

    def clean(self):
        cleaned = super().clean()
        if self.academic_class is not None:
            self.instance.academic_class = self.academic_class
        return cleaned
