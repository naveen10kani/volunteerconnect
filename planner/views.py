import logging
from datetime import datetime, timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import services as svc
from .forms import AnnouncementForm, EventForm, RegisterForm, ShiftForm
from .models import (SKILLS, Announcement, Attendance, AuditLog, Event, Profile, Shift, Signup,
                     SystemState, VolunteerSkill, Zone)

User = get_user_model()
log = logging.getLogger(__name__)


# ---------- helpers ----------
def staff_required(view):
    @wraps(view)
    @login_required
    def inner(request, *a, **kw):
        if not request.user.profile.is_staffish:
            raise PermissionDenied
        return view(request, *a, **kw)
    return inner


def organizer_required(view):
    @wraps(view)
    @login_required
    def inner(request, *a, **kw):
        if not request.user.profile.is_organizer:
            raise PermissionDenied
        return view(request, *a, **kw)
    return inner


def wants_json(request):
    return request.headers.get("X-Requested-With") == "fetch"


def respond(request, result, back="shifts"):
    if wants_json(request):
        return JsonResponse({"ok": result.ok, "code": result.code, "message": result.message,
                             "version": SystemState.current().version}, status=200 if result.ok else 409)
    (messages.success if result.ok else messages.error)(request, result.message)
    target = request.POST.get("next") or request.META.get("HTTP_REFERER") or reverse("shifts")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("shifts")
    return redirect(target)


def shift_qs():
    return Shift.objects.select_related("event", "zone").annotate(
        confirmed=Count("signups", filter=Q(signups__status=Signup.CONFIRMED)),
        waiting=Count("signups", filter=Q(signups__status=Signup.WAITLISTED)))


def decorate(shifts, user):
    shifts = list(shifts)
    mine = {s.shift_id: s.status for s in Signup.objects.filter(
        volunteer=user, shift__in=[s.id for s in shifts], status__in=[Signup.CONFIRMED, Signup.WAITLISTED])}
    # one query for every approved skill instead of one EXISTS per shift card
    approved = set(VolunteerSkill.objects.filter(
        user=user, status=VolunteerSkill.APPROVED).values_list("skill", flat=True))
    for s in shifts:
        s.mine = mine.get(s.id)
        s.vacant = max(s.capacity - s.confirmed, 0)
        s.pct = min(round(100 * s.confirmed / s.capacity), 100) if s.capacity else 0
        s.is_full = s.vacant == 0
        s.manageable = svc.can_manage(user, s)
        s.skill_ok = s.required_skill == "general" or s.required_skill in approved
    return shifts


def filtered_shifts(request):
    g = request.GET
    qs = shift_qs()
    if g.get("past") != "1":
        qs = qs.filter(end__gte=timezone.now())
    if g.get("q"):
        qs = qs.filter(Q(title__icontains=g["q"]) | Q(event__title__icontains=g["q"]) | Q(zone__name__icontains=g["q"]))
    if g.get("zone", "").isdigit():
        qs = qs.filter(zone_id=int(g["zone"]))
    if g.get("event", "").isdigit():
        qs = qs.filter(event_id=int(g["event"]))
    if g.get("skill") in dict(SKILLS):
        qs = qs.filter(required_skill=g["skill"])
    if g.get("date"):
        try:
            d = datetime.fromisoformat(g["date"]).date()
            qs = qs.filter(start__date=d)
        except ValueError:
            pass
    shifts = decorate(qs, request.user)
    status = g.get("status")
    if status == "open":
        shifts = [s for s in shifts if not s.is_full]
    elif status == "full":
        shifts = [s for s in shifts if s.is_full]
    elif status == "mine":
        shifts = [s for s in shifts if s.mine]
    return shifts


# ---------- auth / misc ----------
def health(request):
    with connection.cursor() as c:
        c.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        p = user.profile
        p.display_name = form.cleaned_data["display_name"]
        p.save()
        login(request, user)
        messages.success(request, "Welcome aboard! Pick a shift to get started.")
        return redirect("shifts")
    return render(request, "registration/register.html", {"form": form})


def pulse(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "auth"}, status=401)
    st = SystemState.current()
    unread = Announcement.objects.filter(id__gt=request.user.profile.last_seen_announcement).count()
    return JsonResponse({"version": st.version, "server_time": timezone.localtime().strftime("%H:%M:%S"), "unread": unread})


# ---------- dashboard ----------
@login_required
def dashboard(request):
    p = request.user.profile
    now = timezone.now()
    hour = now.hour
    ctx = {"now": now,
           "greeting": "Good morning" if hour < 12 else ("Good afternoon" if hour < 17 else "Good evening")}
    upcoming = shift_qs().filter(end__gte=now)
    if p.is_staffish:
        shifts = decorate(upcoming, request.user)
        total_cap = sum(s.capacity for s in shifts) or 1
        filled = sum(min(s.confirmed, s.capacity) for s in shifts)
        zones = []
        for z in Zone.objects.all():
            zs = [s for s in shifts if s.zone_id == z.id]
            cap = sum(s.capacity for s in zs)
            zones.append({"zone": z, "cap": cap, "filled": sum(s.confirmed for s in zs),
                          "pct": round(100 * sum(s.confirmed for s in zs) / cap) if cap else 0, "n": len(zs)})
        ctx.update(
            stats={"shifts": len(shifts), "fill": round(100 * filled / total_cap), "open": total_cap - filled,
                   "waiting": sum(s.waiting for s in shifts),
                   "pending": VolunteerSkill.objects.filter(status=VolunteerSkill.REQUESTED).count()},
            zones=zones,
            attention=[s for s in shifts if s.vacant > 0 and s.start <= now + timedelta(hours=48)][:6],
            recent=AuditLog.objects.select_related("actor")[:8])
    else:
        mine = Signup.objects.filter(volunteer=request.user, status__in=[Signup.CONFIRMED, Signup.WAITLISTED],
                                     shift__end__gte=now).select_related("shift__zone", "shift__event").order_by("shift__start")
        ctx.update(my_signups=mine,
                   open_shifts=[s for s in decorate(upcoming, request.user) if not s.is_full and not s.mine][:6])
    ctx["updates"] = Announcement.objects.select_related("shift")[:5]
    if request.GET.get("partial"):
        return render(request, "planner/_dash_live.html", ctx)
    return render(request, "planner/dashboard.html", ctx)


# ---------- shifts ----------
@login_required
def shifts(request):
    return render(request, "planner/shifts.html", {
        "cards": filtered_shifts(request), "zones": Zone.objects.all(), "events": Event.objects.all(),
        "skills": SKILLS, "f": request.GET})


@login_required
def shifts_partial(request):
    return render(request, "planner/_cards.html", {"cards": filtered_shifts(request)})


@login_required
def shift_detail(request, pk):
    shift = get_object_or_404(shift_qs(), pk=pk)
    shift = decorate([shift], request.user)[0]
    roster = shift.signups.select_related("volunteer__profile", "attendance").order_by("created_at", "id")
    ctx = {"s": shift,
           "confirmed": [r for r in roster if r.status == Signup.CONFIRMED],
           "waitlist": [r for r in roster if r.status == Signup.WAITLISTED],
           "history": [r for r in roster if r.status == Signup.WITHDRAWN],
           "notes": shift.announcements.all()[:10],
           "audit": AuditLog.objects.filter(entity="shift", entity_id=shift.id).select_related("actor")[:10],
           "aform": AnnouncementForm()}
    if shift.manageable:
        ctx["volunteers"] = User.objects.filter(profile__role=Profile.VOLUNTEER).select_related("profile").order_by("username")
    if request.GET.get("partial"):
        return render(request, "planner/_detail_live.html", ctx)
    return render(request, "planner/shift_detail.html", ctx)


@staff_required
def shift_edit(request, pk=None):
    obj = get_object_or_404(Shift, pk=pk) if pk else None
    if obj and not svc.can_manage(request.user, obj):
        raise PermissionDenied
    form = ShiftForm(request.POST or None, instance=obj, user=request.user)
    if request.method == "POST" and form.is_valid():
        new_cap = form.cleaned_data["capacity"]
        s = form.save(commit=False)
        if obj:
            old_cap = Shift.objects.get(pk=obj.pk).capacity
            clash = [r.volunteer.get_username() for r in obj.signups.filter(status=Signup.CONFIRMED)
                     if svc.overlapping(r.volunteer, s).exists()]
            if clash:
                form.add_error(None, f"New times would overlap other shifts for: {', '.join(clash)}.")
                return render(request, "planner/shift_form.html", {"form": form, "obj": obj})
            s.capacity = old_cap
        if not svc.can_manage(request.user, s):
            raise PermissionDenied
        s.created_by = s.created_by or request.user
        s.save()
        if obj and new_cap != old_cap:
            svc.set_capacity(request.user, s.id, new_cap)
        else:
            svc.audit(request.user, "shift_update" if obj else "shift_create", "shift", s.id, new={"capacity": s.capacity})
            svc.bump()
        messages.success(request, "Shift saved.")
        return redirect("shift_detail", pk=s.pk)
    return render(request, "planner/shift_form.html", {"form": form, "obj": obj})


@require_POST
@login_required
def act_signup(request, pk):
    get_object_or_404(Shift, pk=pk)
    return respond(request, svc.sign_up(request.user, pk), back="shifts")


@require_POST
@login_required
def act_withdraw(request, pk):
    get_object_or_404(Shift, pk=pk)
    return respond(request, svc.withdraw(request.user, pk), back="shifts")


@require_POST
@staff_required
def act_capacity(request, pk):
    get_object_or_404(Shift, pk=pk)
    try:
        cap = int(request.POST.get("capacity", ""))
    except ValueError:
        return respond(request, svc.Result(False, "invalid", "Capacity must be a number."))
    return respond(request, svc.set_capacity(request.user, pk, cap), back="shift_detail")


@require_POST
@staff_required
def act_assign(request, pk):
    shift = get_object_or_404(Shift.objects.select_related("zone"), pk=pk)
    if not svc.can_manage(request.user, shift):
        raise PermissionDenied
    vol = User.objects.filter(pk=request.POST.get("volunteer", "0") or 0).first()
    if not vol:
        return respond(request, svc.Result(False, "invalid", "Choose a volunteer to assign."))
    return respond(request, svc.sign_up(vol, pk, actor=request.user))


@require_POST
@staff_required
def act_announce(request, pk):
    shift = get_object_or_404(Shift.objects.select_related("zone"), pk=pk)
    if not svc.can_manage(request.user, shift):
        raise PermissionDenied
    f = AnnouncementForm(request.POST)
    if not f.is_valid():
        return respond(request, svc.Result(False, "invalid", "Write a message (max 300 characters)."))
    a = f.save(commit=False)
    a.author, a.shift = request.user, shift
    a.save()
    svc.audit(request.user, "announce", "shift", shift.id, new={"message": a.message})
    svc.bump()
    return respond(request, svc.Result(True, "announced", "Announcement sent."))


@require_POST
@staff_required
def act_attendance(request, pk):
    signup = get_object_or_404(Signup.objects.select_related("shift__zone"), pk=pk)
    if not svc.can_manage(request.user, signup.shift):
        raise PermissionDenied
    if signup.status != Signup.CONFIRMED:
        return respond(request, svc.Result(False, "invalid", "Only confirmed volunteers can be marked."))
    present = request.POST.get("present") == "1"
    att, _ = Attendance.objects.get_or_create(signup=signup)
    old = {"present": att.present}
    att.present, att.marked_by, att.marked_at = present, request.user, timezone.now()
    att.save()
    svc.audit(request.user, "attendance", "signup", signup.id, old=old, new={"present": present},
              message=signup.volunteer.get_username())
    svc.bump()
    return respond(request, svc.Result(True, "attendance", "Attendance saved."))


# ---------- events ----------
@staff_required
def events(request):
    return render(request, "planner/events.html", {"events": Event.objects.annotate(n=Count("shifts"))})


@organizer_required
def event_edit(request, pk=None):
    obj = get_object_or_404(Event, pk=pk) if pk else None
    form = EventForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        e = form.save(commit=False)
        e.created_by = e.created_by or request.user
        e.save()
        svc.audit(request.user, "event_save", "event", e.id, new={"title": e.title})
        svc.bump()
        messages.success(request, "Event saved.")
        return redirect("events")
    return render(request, "planner/event_form.html", {"form": form, "obj": obj})


# ---------- roles ----------
@login_required
def roles(request):
    mine = {s.skill: s for s in VolunteerSkill.objects.filter(user=request.user)}
    ctx = {"skill_rows": [(k, label, mine.get(k)) for k, label in SKILLS if k != "general"]}
    if request.user.profile.is_staffish:
        ctx["pending"] = VolunteerSkill.objects.filter(status=VolunteerSkill.REQUESTED).select_related("user__profile")
    if request.method == "POST":
        skill = request.POST.get("skill")
        if skill in dict(SKILLS) and skill != "general":
            _, created = svc.request_skill(request.user, skill)
            messages.success(request, "Request sent for approval." if created else "You've already requested this role.")
        return redirect("roles")
    return render(request, "planner/roles.html", ctx)


@require_POST
@staff_required
def act_decide_role(request, pk):
    get_object_or_404(VolunteerSkill, pk=pk)
    return respond(request, svc.decide_skill(request.user, pk, request.POST.get("decision") == "approve"), back="roles")


# ---------- updates / audit ----------
@login_required
def updates(request):
    items = list(Announcement.objects.select_related("shift", "author__profile")[:60])
    p = request.user.profile
    if items:
        p.last_seen_announcement = max(p.last_seen_announcement, items[0].id)
        p.save(update_fields=["last_seen_announcement"])
    return render(request, "planner/updates.html", {"items": items})


@staff_required
def audit_log(request):
    qs = AuditLog.objects.select_related("actor")
    g = request.GET
    if g.get("result") in ("accepted", "rejected"):
        qs = qs.filter(result=g["result"])
    if g.get("action"):
        qs = qs.filter(action=g["action"])
    if g.get("q"):
        qs = qs.filter(Q(message__icontains=g["q"]) | Q(actor__username__icontains=g["q"]))
    return render(request, "planner/audit.html", {
        "rows": qs[:200], "actions": AuditLog.objects.values_list("action", flat=True).distinct(), "f": g})


# ---------- error pages ----------
def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_404(request, exception=None):
    return render(request, "404.html", status=404)


def error_500(request):
    log.exception("Unhandled server error at %s", request.path)
    return render(request, "500.html", status=500)
