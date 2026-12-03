from django.contrib.auth import views as auth_views
from django.urls import path
from . import views as v

urlpatterns = [
    path("", v.dashboard, name="dashboard"),
    path("health/", v.health, name="health"),
    path("login/", auth_views.LoginView.as_view(template_name="registration/login.html", redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("register/", v.register, name="register"),
    path("shifts/", v.shifts, name="shifts"),
    path("shifts/partial/", v.shifts_partial, name="shifts_partial"),
    path("shifts/new/", v.shift_edit, name="shift_new"),
    path("shifts/<int:pk>/", v.shift_detail, name="shift_detail"),
    path("shifts/<int:pk>/edit/", v.shift_edit, name="shift_edit"),
    path("shifts/<int:pk>/signup/", v.act_signup, name="act_signup"),
    path("shifts/<int:pk>/withdraw/", v.act_withdraw, name="act_withdraw"),
    path("shifts/<int:pk>/capacity/", v.act_capacity, name="act_capacity"),
    path("shifts/<int:pk>/assign/", v.act_assign, name="act_assign"),
    path("shifts/<int:pk>/announce/", v.act_announce, name="act_announce"),
    path("signups/<int:pk>/attendance/", v.act_attendance, name="act_attendance"),
    path("events/", v.events, name="events"),
    path("events/new/", v.event_edit, name="event_new"),
    path("events/<int:pk>/edit/", v.event_edit, name="event_edit"),
    path("roles/", v.roles, name="roles"),
    path("roles/<int:pk>/decide/", v.act_decide_role, name="act_decide_role"),
    path("updates/", v.updates, name="updates"),
    path("audit/", v.audit_log, name="audit"),
    path("api/pulse/", v.pulse, name="pulse"),
]
