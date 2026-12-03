import os
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from planner import services as svc
from planner.models import Announcement, Event, Profile, Shift, VolunteerSkill, Zone

User = get_user_model()


class Command(BaseCommand):
    help = "Create synthetic demo data (no real personal data). Safe to run repeatedly."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing shifts/events first")

    def handle(self, *args, **opts):
        if opts["reset"]:
            Event.objects.all().delete()
        if Event.objects.exists():
            self.stdout.write("Demo data already present; skipping (use --reset to rebuild).")
            return
        pw = settings.DEMO_PASSWORD or os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(9)
        if not (settings.DEMO_PASSWORD or os.environ.get("DEMO_PASSWORD")):
            self.stdout.write(f"Generated demo password: {pw}")

        def user(name, display, role, superuser=False):
            u, created = User.objects.get_or_create(username=name)
            if created:
                u.set_password(pw)
            if superuser:
                u.is_superuser = u.is_staff = True
            if created or superuser:
                u.save()
            # Never assume the post_save signal fired: create the profile if missing.
            p, _ = Profile.objects.get_or_create(user=u, defaults={"role": role})
            p.role, p.display_name = role, display
            p.save()
            return u

        user("admin_demo", "Admin Demo", Profile.ADMIN, True)
        org = user("organizer_maya", "Maya (Organizer)", Profile.ORGANIZER)
        north = user("lead_north", "Nikhil (North lead)", Profile.ZONE_LEAD)
        south = user("lead_south", "Sana (River lead)", Profile.ZONE_LEAD)
        names = ["Aanya", "Bram", "Chitra", "Dev", "Esha", "Farid", "Gita", "Hari", "Isha", "Jon"]
        vols = [user(f"vol{i + 1:02d}", n, Profile.VOLUNTEER) for i, n in enumerate(names)]

        z_n = Zone.objects.create(name="North Gate", color="#7c6cff", lead=north)
        z_h = Zone.objects.create(name="Main Hall", color="#37d9ad", lead=org)
        z_r = Zone.objects.create(name="Riverside", color="#ffc24b", lead=south)
        e1 = Event.objects.create(title="City Food Festival", venue="Central Grounds", created_by=org,
                                  description="Weekend street-food festival with stage acts.")
        e2 = Event.objects.create(title="Riverside Cleanup Day", venue="Old Bridge Ghat", created_by=org,
                                  description="Community cleanup and tree planting.")
        now = timezone.localtime()
        day = lambda d, h: (now + timedelta(days=d)).replace(hour=h, minute=0, second=0, microsecond=0)
        soon = (now + timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)
        spec = [
            (e1, z_n, "Gate check-in", soon, soon + timedelta(hours=3), 4, "general"),
            (e1, z_n, "Gate check-in (evening)", day(1, 16), day(1, 20), 4, "general"),
            (e1, z_h, "Registration desk", day(1, 9), day(1, 13), 3, "registration"),
            (e1, z_h, "Stage setup", day(1, 10), day(1, 14), 5, "stage"),
            (e1, z_h, "Stage crew — headline act", day(1, 18), day(1, 22), 2, "stage"),
            (e1, z_n, "First aid post", day(2, 10), day(2, 18), 2, "first_aid"),
            (e1, z_h, "Info booth", day(2, 12), day(2, 16), 6, "general"),
            (e2, z_r, "Litter pick — east bank", day(2, 7), day(2, 11), 8, "general"),
            (e2, z_r, "Tree planting crew", day(2, 9), day(2, 13), 5, "general"),
            (e2, z_r, "Supply van driver", day(2, 6), day(2, 12), 1, "driver"),
            (e2, z_r, "Recycling sort", day(3, 9), day(3, 12), 4, "general"),
        ]
        shifts = [Shift.objects.create(event=e, zone=z, title=t, start=s, end=en, capacity=c, required_skill=sk, created_by=org)
                  for e, z, t, s, en, c, sk in spec]
        for v, sk in [(vols[2], "first_aid"), (vols[3], "stage"), (vols[0], "registration"), (vols[4], "driver")]:
            VolunteerSkill.objects.create(user=v, skill=sk, status=VolunteerSkill.APPROVED, decided_by=org)
        VolunteerSkill.objects.create(user=vols[5], skill="first_aid")
        VolunteerSkill.objects.create(user=vols[6], skill="stage")

        for i in (0, 1, 2, 3):
            svc.sign_up(vols[i], shifts[1].id)
        svc.sign_up(vols[0], shifts[2].id)
        svc.sign_up(vols[3], shifts[4].id)
        svc.sign_up(vols[6], shifts[8].id)
        svc.sign_up(vols[7], shifts[8].id)
        svc.sign_up(vols[4], shifts[9].id)
        svc.sign_up(vols[2], shifts[5].id)
        Announcement.objects.create(author=org, kind=Announcement.URGENT, message="Welcome! Bring a water bottle and wear closed shoes on all shifts.")
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(shifts)} shifts, {len(vols)} volunteers. Demo password applies to all demo users."))
