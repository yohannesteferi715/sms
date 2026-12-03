"""Login, logout, and password flows."""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LogoutView, PasswordChangeDoneView, PasswordChangeView
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy

from ..forms import AdminSetPasswordForm, SchoolLoginForm, SchoolPasswordChangeForm
from ..models import User
from .access import safe_next_url


def school_login(request):
    if request.user.is_authenticated:
        if request.user.is_student_user:
            return redirect('school:my_dashboard')
        return redirect('school:dashboard')
    next_url = safe_next_url(request, request.POST.get('next') or request.GET.get('next'))
    form = SchoolLoginForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        login(request, user)
        if user.is_student_user:
            if next_url.startswith('/my/'):
                return redirect(next_url)
            return redirect('school:my_dashboard')
        if next_url:
            return redirect(next_url)
        return redirect('school:dashboard')
    return render(request, 'school/login.html', {'form': form, 'next': next_url})


@login_required
def admin_set_password(request, user_pk):
    """School administrators set a new password for a staff or student user."""
    if not request.user.is_school_admin:
        raise Http404()
    target = get_object_or_404(User, pk=user_pk)
    if target.is_superuser and not request.user.is_superuser:
        raise Http404()
    if target.pk == request.user.pk:
        messages.info(request, 'Use Password in the menu to change your own account.')
        return redirect('school:password_change')

    next_path = safe_next_url(request, request.POST.get('next') or request.GET.get('next'))
    if request.method == 'POST':
        form = AdminSetPasswordForm(request.POST)
        form.target_user = target
        if form.is_valid():
            target.set_password(form.cleaned_data['password1'])
            target.save(update_fields=['password'])
            messages.success(request, f'New password saved for {target.username}.')
            if next_path:
                return redirect(next_path)
            return redirect('school:dashboard')
    else:
        form = AdminSetPasswordForm(initial={'next': next_path})
    return render(
        request,
        'school/admin_set_password.html',
        {
            'form': form,
            'target_user': target,
            'next_path': next_path,
        },
    )


class SchoolPasswordChangeView(LoginRequiredMixin, PasswordChangeView):
    form_class = SchoolPasswordChangeForm
    template_name = 'school/password_change.html'
    success_url = reverse_lazy('school:password_change_done')


class SchoolPasswordChangeDoneView(LoginRequiredMixin, PasswordChangeDoneView):
    template_name = 'school/password_change_done.html'


class SchoolLogoutView(LogoutView):
    next_page = reverse_lazy('school:login')
