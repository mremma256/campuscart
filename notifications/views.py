"""The notifications page."""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import ListView

from .models import Notification


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = "notifications/list.html"
    context_object_name = "notifications"
    paginate_by = 30

    def get_queryset(self):
        return self.request.user.notifications.select_related("order")


class OpenNotificationView(LoginRequiredMixin, View):
    """Mark one notification read and go to its order."""

    def get(self, request, pk):
        note = get_object_or_404(Notification, pk=pk, user=request.user)
        if not note.is_read:
            note.is_read = True
            note.save(update_fields=["is_read"])
        return redirect(note.get_absolute_url())


class MarkAllReadView(LoginRequiredMixin, View):
    def post(self, request):
        request.user.notifications.filter(is_read=False).update(is_read=True)
        return redirect("notifications:list")
