"""School administrator directory and account creation (administrators)."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import ListView

from ..forms import AdminUserForm
from ..models import User
from .mixins import AdminMixin


class AdminListView(AdminMixin, ListView):
    model = User
    template_name = 'school/admin_list.html'
    context_object_name = 'admins'

    def get_queryset(self):
        return User.objects.filter(Q(role=User.Role.ADMIN) | Q(is_superuser=True)).order_by(
            'last_name', 'first_name', 'username'
        )


@login_required
def admin_create(request):
    """Create a non-superuser school administrator account as a superuser."""
    if not request.user.is_superuser:
        raise Http404()
    if request.method == 'POST':
        form = AdminUserForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            with transaction.atomic():
                User.objects.create_user(
                    username=d['username'],
                    password=d['password1'],
                    email=d.get('email') or '',
                    first_name=d['first_name'],
                    last_name=d['last_name'],
                    role=User.Role.ADMIN,
                    is_staff=False,
                    is_superuser=False,
                )
            messages.success(
                request,
                f'Administrator account "{d["username"]}" created.',
            )
            return redirect('school:admin_list')
    else:
        form = AdminUserForm()
    return render(request, 'school/admin_form.html', {'form': form})


@login_required
def admin_toggle_active(request, pk):
    """Superadmin-only: activate or deactivate another administrator account."""
    if not request.user.is_superuser:
        raise Http404()
    target = get_object_or_404(User, pk=pk)
    if target.pk == request.user.pk:
        messages.error(request, 'You cannot deactivate your own account.')
        return redirect('school:admin_list')
    target.is_active = not target.is_active
    target.save()
    action = 'activated' if target.is_active else 'deactivated'
    messages.success(request, f'Administrator "{target.username}" {action}.')
    return redirect('school:admin_list')
