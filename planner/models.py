from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

User = settings.AUTH_USER_MODEL

SKILLS = [("general", "General"), ("first_aid", "First aid"), ("driver", "Driver"),
          ("registration", "Registration desk"), ("stage", "Stage crew")]


class Profile(models.Model):
    VOLUNTEER, ORGANIZER, ZONE_LEAD, ADMIN = "volunteer", "organizer", "zone_lead", "admin"
    ROLES = [(VOLUNTEER, "Volunteer"), (ORGANIZER, "Organizer"), (ZONE_LEAD, "Zone lead"), (ADMIN, "Administrator")]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=12, choices=ROLES, default=VOLUNTEER)
    display_name = models.CharField(max_length=60, blank=True)
    last_seen_announcement = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.display_name or self.user.get_username()

    @property
    def name(self):
        return self.display_name or self.user.get_username()

    @property
    def is_staffish(self):
        return self.role in (self.ORGANIZER, self.ZONE_LEAD, self.ADMIN)

    @property
    def is_organizer(self):
        return self.role in (self.ORGANIZER, self.ADMIN)


class Zone(models.Model):
    name = models.CharField(max_length=60, unique=True)
    color = models.CharField(max_length=7, default="#6C5CE7")
    lead = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="led_zones")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class VolunteerSkill(models.Model):
    REQUESTED, APPROVED, REJECTED = "requested", "approved", "rejected"
    STATUS = [(REQUESTED, "Requested"), (APPROVED, "Approved"), (REJECTED, "Rejected")]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="skills")
    skill = models.CharField(max_length=20, choices=SKILLS)
    status = models.CharField(max_length=10, choices=STATUS, default=REQUESTED)
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "skill"], name="uniq_user_skill")]


class Event(models.Model):
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    venue = models.CharField(max_length=120, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


class Shift(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="shifts")
    zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name="shifts")
    title = models.CharField(max_length=120)
    start = models.DateTimeField()
    end = models.DateTimeField()
    capacity = models.PositiveIntegerField(default=4)
    required_skill = models.CharField(max_length=20, choices=SKILLS, default="general")
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(end__gt=F("start")), name="shift_end_after_start"),
            models.CheckConstraint(condition=Q(capacity__gte=1), name="shift_capacity_positive"),
        ]

    def __str__(self):
        return f"{self.title} ({self.event})"

    @property
    def confirmed_count(self):
        return self.signups.filter(status=Signup.CONFIRMED).count()

    @property
    def vacancies(self):
        return max(self.capacity - self.confirmed_count, 0)


class Signup(models.Model):
    CONFIRMED, WAITLISTED, WITHDRAWN = "confirmed", "waitlisted", "withdrawn"
    STATUS = [(CONFIRMED, "Confirmed"), (WAITLISTED, "Waitlisted"), (WITHDRAWN, "Withdrawn")]
    volunteer = models.ForeignKey(User, on_delete=models.CASCADE, related_name="signups")
    shift = models.ForeignKey(Shift, on_delete=models.CASCADE, related_name="signups")
    status = models.CharField(max_length=10, choices=STATUS)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [models.UniqueConstraint(
            fields=["volunteer", "shift"], condition=Q(status__in=["confirmed", "waitlisted"]),
            name="one_active_signup_per_shift")]


class Attendance(models.Model):
    signup = models.OneToOneField(Signup, on_delete=models.CASCADE, related_name="attendance")
    present = models.BooleanField(default=False)
    marked_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    marked_at = models.DateTimeField(default=timezone.now)


class Announcement(models.Model):
    INFO, CHANGE, URGENT = "info", "change", "urgent"
    KINDS = [(INFO, "Info"), (CHANGE, "Schedule change"), (URGENT, "Urgent")]
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    shift = models.ForeignKey(Shift, null=True, blank=True, on_delete=models.CASCADE, related_name="announcements")
    kind = models.CharField(max_length=8, choices=KINDS, default=INFO)
    message = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class AuditLog(models.Model):
    ACCEPTED, REJECTED = "accepted", "rejected"
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=40)
    entity = models.CharField(max_length=40)
    entity_id = models.PositiveIntegerField(null=True)
    old_state = models.JSONField(default=dict, blank=True)
    new_state = models.JSONField(default=dict, blank=True)
    result = models.CharField(max_length=10, default=ACCEPTED)
    message = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class SystemState(models.Model):
    """Single row; `version` increases on every accepted change so clients know when to refresh."""
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(default=timezone.now)

    @classmethod
    def current(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
