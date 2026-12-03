"""Teacher directory and account management (administrators)."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import DetailView, ListView

from ..forms import TeacherProfileForm, TeacherUserForm, TeacherUserUpdateForm
from ..models import TeacherProfile, User
from .mixins import AdminMixin


class TeacherListView(AdminMixin, ListView):
    model = TeacherProfile
    template_name = 'school/teacher_list.html'
    context_object_name = 'teachers'


class TeacherDetailView(AdminMixin, DetailView):
    model = TeacherProfile
    template_name = 'school/teacher_detail.html'
    context_object_name = 'teacher'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['sections'] = self.object.sections.select_related('subject')
        return ctx


@login_required
def teacher_create(request):
    if not request.user.is_school_admin:
        raise Http404()
    if request.method == 'POST':
        uform = TeacherUserForm(request.POST)
        if uform.is_valid():
            d = uform.cleaned_data
            with transaction.atomic():
                user = User.objects.create_user(
                    username=d['username'],
                    password=d['password1'],
                    email=d.get('email') or '',
                    first_name=d['first_name'],
                    last_name=d['last_name'],
                    role=User.Role.TEACHER,
                    is_staff=False,
                )
                TeacherProfile.objects.create(
                    user=user,
                    employee_id=d['employee_id'],
                    phone=d.get('phone', ''),
                    department=d.get('department', ''),
                )
            messages.success(request, 'Teacher account created.')
            return redirect('school:teacher_list')
    else:
        uform = TeacherUserForm()
    return render(request, 'school/teacher_form.html', {'uform': uform, 'creating': True})


@login_required
def teacher_edit(request, pk):
    if not request.user.is_school_admin:
        raise Http404()
    profile = get_object_or_404(TeacherProfile, pk=pk)
    if request.method == 'POST':
        uform = TeacherUserUpdateForm(request.POST, instance=profile.user)
        pform = TeacherProfileForm(request.POST, instance=profile)
        if uform.is_valid() and pform.is_valid():
            with transaction.atomic():
                uform.save()
                pform.save()
            messages.success(request, 'Teacher updated.')
            return redirect('school:teacher_detail', pk=profile.pk)
    else:
        uform = TeacherUserUpdateForm(instance=profile.user)
        pform = TeacherProfileForm(instance=profile)
    return render(
        request,
        'school/teacher_form.html',
        {'uform': uform, 'pform': pform, 'teacher': profile, 'creating': False},
    )
