"""All business rules live here so views, tests and management commands share one code path."""
from dataclasses import dataclass
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import (Announcement, AuditLog, Profile, Shift, Signup, SystemState, VolunteerSkill)


@dataclass
class Result:
    ok: bool
    code: str
    message: str


def bump():
    SystemState.current()
    SystemState.objects.filter(pk=1).update(version=F("version") + 1, updated_at=timezone.now())


def audit(actor, action, entity, entity_id, old=None, new=None, ok=True, message=""):
    AuditLog.objects.create(
        actor=actor, action=action, entity=entity, entity_id=entity_id, old_state=old or {},
        new_state=new or {}, result=AuditLog.ACCEPTED if ok else AuditLog.REJECTED, message=message[:300])


def announce(author, message, kind=Announcement.INFO, shift=None):
    Announcement.objects.create(author=author, message=message[:300], kind=kind, shift=shift)


def can_manage(user, shift):
    p = getattr(user, "profile", None)
    if p is None:
        return False
    if p.is_organizer:
        return True
    return p.role == Profile.ZONE_LEAD and shift.zone.lead_id == user.id


def overlapping(volunteer, shift):
    return (Signup.objects.filter(volunteer=volunteer, status=Signup.CONFIRMED,
                                  shift__start__lt=shift.end, shift__end__gt=shift.start)
            .exclude(shift_id=shift.id).select_related("shift"))


def has_skill(volunteer, shift):
    if shift.required_skill == "general":
        return True
    return VolunteerSkill.objects.filter(user=volunteer, skill=shift.required_skill,
                                         status=VolunteerSkill.APPROVED).exists()


def _snap(shift):
    return {"capacity": shift.capacity, "confirmed": shift.signups.filter(status=Signup.CONFIRMED).count(),
            "waitlisted": shift.signups.filter(status=Signup.WAITLISTED).count()}


def _reject(actor, action, shift, volunteer, code, msg):
    audit(actor, action, "shift", shift.id, new={"volunteer": volunteer.get_username()}, ok=False, message=msg)
    return Result(False, code, msg)


def sign_up(volunteer, shift_id, actor=None):
    """Idempotent, race-safe signup. Locks the shift row, then re-checks every rule inside the lock."""
    actor = actor or volunteer
    with transaction.atomic():
        shift = Shift.objects.select_for_update().select_related("zone").get(pk=shift_id)
        if shift.end <= timezone.now():
            return _reject(actor, "signup", shift, volunteer, "past", "This shift has already ended.")
        existing = Signup.objects.filter(volunteer=volunteer, shift=shift,
                                         status__in=[Signup.CONFIRMED, Signup.WAITLISTED]).first()
        if existing:
            audit(actor, "signup", "shift", shift.id, new={"status": existing.status}, ok=True,
                  message="Duplicate request ignored (idempotent).")
            return Result(True, "duplicate", f"Already {existing.status} for this shift.")
        if not has_skill(volunteer, shift):
            return _reject(actor, "signup", shift, volunteer, "unapproved_role",
                           f"Role '{shift.get_required_skill_display()}' is not approved for this volunteer.")
        clash = overlapping(volunteer, shift).first()
        if clash:
            return _reject(actor, "signup", shift, volunteer, "overlap",
                           f"Overlaps with '{clash.shift.title}' ({timezone.localtime(clash.shift.start):%d %b %H:%M}).")
        old = _snap(shift)
        full = old["confirmed"] >= shift.capacity
        status = Signup.WAITLISTED if full else Signup.CONFIRMED
        Signup.objects.create(volunteer=volunteer, shift=shift, status=status)
        audit(actor, "signup" if actor == volunteer else "assign", "shift", shift.id, old=old, new=_snap(shift),
              message=f"{volunteer.get_username()} -> {status}")
        bump()
    if status == Signup.WAITLISTED:
        return Result(True, "waitlisted", "Shift is full. You are on the waitlist and will be promoted automatically.")
    return Result(True, "confirmed", "You're in! Shift confirmed.")


def promote_waitlist(shift):
    """Caller must hold the shift lock. Promotes earliest waitlisted volunteers that fit and do not clash."""
    promoted = []
    for s in shift.signups.filter(status=Signup.WAITLISTED).order_by("created_at", "id"):
        if shift.signups.filter(status=Signup.CONFIRMED).count() >= shift.capacity:
            break
        if overlapping(s.volunteer, shift).exists():
            continue
        s.status = Signup.CONFIRMED
        s.save(update_fields=["status", "updated_at"])
        promoted.append(s.volunteer.get_username())
    return promoted


def withdraw(volunteer, shift_id, actor=None):
    actor = actor or volunteer
    with transaction.atomic():
        shift = Shift.objects.select_for_update().get(pk=shift_id)
        s = Signup.objects.filter(volunteer=volunteer, shift=shift,
                                  status__in=[Signup.CONFIRMED, Signup.WAITLISTED]).first()
        if not s:
            return _reject(actor, "withdraw", shift, volunteer, "not_signed_up", "No active signup to withdraw.")
        old = _snap(shift)
        s.status = Signup.WITHDRAWN
        s.save(update_fields=["status", "updated_at"])
        promoted = promote_waitlist(shift)
        audit(actor, "withdraw", "shift", shift.id, old=old, new=_snap(shift),
              message=f"{volunteer.get_username()} withdrew; promoted: {', '.join(promoted) or 'none'}")
        if promoted:
            announce(actor, f"'{shift.title}': {', '.join(promoted)} moved off the waitlist.", Announcement.CHANGE, shift)
        bump()
    return Result(True, "withdrawn", "You've withdrawn from this shift.")


def set_capacity(actor, shift_id, new_capacity):
    """Change capacity mid-session. Over-capacity volunteers (latest first) move to the waitlist; history is kept."""
    with transaction.atomic():
        shift = Shift.objects.select_for_update().select_related("zone").get(pk=shift_id)
        if not can_manage(actor, shift):
            return _reject(actor, "set_capacity", shift, actor, "forbidden", "You cannot manage this shift.")
        if new_capacity < 1:
            return _reject(actor, "set_capacity", shift, actor, "invalid", "Capacity must be at least 1.")
        old = _snap(shift)
        shift.capacity = new_capacity
        shift.save(update_fields=["capacity"])
        confirmed = list(shift.signups.filter(status=Signup.CONFIRMED).order_by("-created_at", "-id"))
        bumped = []
        for s in confirmed[: max(len(confirmed) - new_capacity, 0)]:
            s.status = Signup.WAITLISTED
            s.save(update_fields=["status", "updated_at"])
            bumped.append(s.volunteer.get_username())
        promoted = promote_waitlist(shift) if not bumped else []
        audit(actor, "set_capacity", "shift", shift.id, old=old, new=_snap(shift),
              message=f"bumped to waitlist: {', '.join(bumped) or 'none'}; promoted: {', '.join(promoted) or 'none'}")
        announce(actor, f"'{shift.title}' capacity is now {new_capacity}."
                 + (f" {len(bumped)} volunteer(s) moved to waitlist." if bumped else ""), Announcement.CHANGE, shift)
        bump()
    return Result(True, "capacity", f"Capacity set to {new_capacity}." + (f" {len(bumped)} moved to waitlist." if bumped else ""))


def request_skill(user, skill):
    obj, created = VolunteerSkill.objects.get_or_create(user=user, skill=skill)
    if created:
        audit(user, "skill_request", "skill", obj.id, new={"skill": skill})
        bump()
    return obj, created


def decide_skill(actor, skill_id, approve):
    p = actor.profile
    if not p.is_staffish:
        return Result(False, "forbidden", "Only organizers and zone leads can decide role requests.")
    with transaction.atomic():
        obj = VolunteerSkill.objects.select_for_update().get(pk=skill_id)
        old = {"status": obj.status}
        obj.status = VolunteerSkill.APPROVED if approve else VolunteerSkill.REJECTED
        obj.decided_by = actor
        obj.save()
        audit(actor, "skill_decision", "skill", obj.id, old=old, new={"status": obj.status},
              message=f"{obj.user.get_username()} / {obj.skill}")
        bump()
    return Result(True, obj.status, f"Role {obj.status}.")
