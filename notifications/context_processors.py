"""Unread notification count for the bell in the navigation bar."""


def unread_notifications(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    return {"unread_count": user.notifications.filter(is_read=False).count()}
