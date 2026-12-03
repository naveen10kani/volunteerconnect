from django.conf import settings
from .models import Announcement, SystemState

def globals(request):
    ctx = {"DEMO_MODE": settings.DEMO_MODE, "DEMO_PASSWORD": settings.DEMO_PASSWORD if settings.DEMO_MODE else ""}
    u = getattr(request, "user", None)
    if u is not None and u.is_authenticated and hasattr(u, "profile"):
        ctx["unread_changes"] = Announcement.objects.filter(id__gt=u.profile.last_seen_announcement).count()
        ctx["live_version"] = SystemState.current().version
    return ctx
