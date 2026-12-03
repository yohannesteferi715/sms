from django import forms

from ..models import AnnualLearningTask, ClassSubject, LearningTaskSubmission
from .common import input_class


class AnnualLearningTaskForm(forms.ModelForm):
    class Meta:
        model = AnnualLearningTask
        fields = ['class_subject', 'kind', 'title', 'topic', 'textbook', 'pages', 'instructions', 'attachment', 'term', 'assessment_rule', 'assigned_on', 'due_date', 'max_points', 'allow_submission', 'published']
        widgets = {'assigned_on': forms.DateInput(attrs={'type': 'date'}), 'due_date': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, teacher=None, offerings=None, **kwargs):
        super().__init__(*args, **kwargs)
        if offerings is not None:
            self.fields['class_subject'].queryset = offerings
        elif teacher:
            self.fields['class_subject'].queryset = ClassSubject.objects.filter(teacher=teacher).select_related('academic_class', 'subject')
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', input_class())


class LearningTaskSubmissionForm(forms.ModelForm):
    class Meta:
        model = LearningTaskSubmission
        fields = ['text_response', 'attachment']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', input_class())

    def clean_attachment(self):
        upload = self.cleaned_data.get('attachment')
        if upload and upload.name.rsplit('.', 1)[-1].lower() not in {'pdf', 'png', 'jpg', 'jpeg', 'doc', 'docx'}:
            raise forms.ValidationError('Upload a PDF, image, or Word document.')
        return upload
