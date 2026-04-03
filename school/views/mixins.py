"""Access control mixins for staff vs student vs administrator."""

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect
from django.utils.decorators import method_decorator


class StaffMixin:
    @method_decorator(login_required)
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_student_user:
            return redirect('school:my_dashboard')
        return super().dispatch(request, *args, **kwargs)


class AdminMixin(StaffMixin):
    @method_decorator(login_required)
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_school_admin:
            raise Http404()
        return super().dispatch(request, *args, **kwargs)
