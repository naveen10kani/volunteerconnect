import threading
from datetime import timedelta
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from . import services as svc
from .models import AuditLog, Event, Profile, Shift, Signup, SystemState, VolunteerSkill, Zone

User = get_user_model()


def make_user(name, role=Profile.VOLUNTEER):
    u = User.objects.create_user(name, password="pw-Test-12345")
    u.profile.role = role
    u.profile.save()
    return u


class Base(TestCase):
    def setUp(self):
        self.org = make_user("org", Profile.ORGANIZER)
        self.lead = make_user("lead", Profile.ZONE_LEAD)
        self.other_lead = make_user("lead2", Profile.ZONE_LEAD)
        self.v1, self.v2, self.v3 = make_user("v1"), make_user("v2"), make_user("v3")
        self.zone = Zone.objects.create(name="Z1", lead=self.lead)
        self.event = Event.objects.create(title="Ev")
        self.t0 = (timezone.now() + timedelta(days=3)).replace(minute=0, second=0, microsecond=0)

    def shift(self, title="S", start_h=0, hours=3, cap=2, skill="general"):
        s = self.t0 + timedelta(hours=start_h)
        return Shift.objects.create(event=self.event, zone=self.zone, title=title, start=s,
                                    end=s + timedelta(hours=hours), capacity=cap, required_skill=skill)


class RuleTests(Base):
    def test_01_signup_confirms(self):
        r = svc.sign_up(self.v1, self.shift().id)
        self.assertTrue(r.ok); self.assertEqual(r.code, "confirmed")

    def test_02_duplicate_is_idempotent(self):
        s = self.shift()
        svc.sign_up(self.v1, s.id); r = svc.sign_up(self.v1, s.id)
        self.assertEqual(r.code, "duplicate")
        self.assertEqual(Signup.objects.filter(volunteer=self.v1, shift=s).count(), 1)

    def test_03_overlap_rejected(self):
        a, b = self.shift("A", 0, 3), self.shift("B", 2, 3)
        svc.sign_up(self.v1, a.id); r = svc.sign_up(self.v1, b.id)
        self.assertFalse(r.ok); self.assertEqual(r.code, "overlap")

    def test_04_back_to_back_allowed(self):
        a, b = self.shift("A", 0, 3), self.shift("B", 3, 2)
        svc.sign_up(self.v1, a.id)
        self.assertTrue(svc.sign_up(self.v1, b.id).ok)

    def test_05_full_shift_waitlists(self):
        s = self.shift(cap=1)
        svc.sign_up(self.v1, s.id); r = svc.sign_up(self.v2, s.id)
        self.assertEqual(r.code, "waitlisted")

    def test_06_last_seat_never_exceeds_capacity(self):
        s = self.shift(cap=1)
        results = [svc.sign_up(u, s.id).code for u in (self.v1, self.v2, self.v3)]
        self.assertEqual(results.count("confirmed"), 1)
        self.assertEqual(Signup.objects.filter(shift=s, status="confirmed").count(), 1)

    def test_07_unapproved_role_rejected(self):
        s = self.shift(skill="first_aid")
        self.assertEqual(svc.sign_up(self.v1, s.id).code, "unapproved_role")
        VolunteerSkill.objects.create(user=self.v1, skill="first_aid", status="requested")
        self.assertEqual(svc.sign_up(self.v1, s.id).code, "unapproved_role")

    def test_08_approved_role_accepted(self):
        s = self.shift(skill="first_aid")
        sk = VolunteerSkill.objects.create(user=self.v1, skill="first_aid")
        self.assertTrue(svc.decide_skill(self.org, sk.id, True).ok)
        self.assertTrue(svc.sign_up(self.v1, s.id).ok)

    def test_09_volunteer_cannot_decide_roles(self):
        sk = VolunteerSkill.objects.create(user=self.v1, skill="driver")
        self.assertFalse(svc.decide_skill(self.v2, sk.id, True).ok)

    def test_10_withdraw_promotes_waitlist(self):
        s = self.shift(cap=1)
        svc.sign_up(self.v1, s.id); svc.sign_up(self.v2, s.id)
        svc.withdraw(self.v1, s.id)
        self.assertEqual(Signup.objects.get(volunteer=self.v2, shift=s).status, "confirmed")

    def test_11_withdraw_without_signup_rejected(self):
        self.assertEqual(svc.withdraw(self.v1, self.shift().id).code, "not_signed_up")

    def test_12_capacity_reduction_bumps_latest_and_keeps_history(self):
        s = self.shift(cap=3)
        for u in (self.v1, self.v2, self.v3):
            svc.sign_up(u, s.id)
        before = AuditLog.objects.count()
        self.assertTrue(svc.set_capacity(self.org, s.id, 1).ok)
        st = {x.volunteer.username: x.status for x in s.signups.all()}
        self.assertEqual(st, {"v1": "confirmed", "v2": "waitlisted", "v3": "waitlisted"})
        self.assertGreater(AuditLog.objects.count(), before)
        self.assertEqual(s.signups.count(), 3)

    def test_13_capacity_increase_promotes(self):
        s = self.shift(cap=1)
        svc.sign_up(self.v1, s.id); svc.sign_up(self.v2, s.id)
        svc.set_capacity(self.org, s.id, 2)
        self.assertEqual(s.signups.filter(status="confirmed").count(), 2)

    def test_14_hidden_challenge_reduce_then_assign_clash(self):
        a, b = self.shift("A", 0, 3, cap=2), self.shift("B", 1, 3, cap=2)
        svc.sign_up(self.v1, a.id); svc.sign_up(self.v2, a.id)
        svc.set_capacity(self.org, a.id, 1)
        r = svc.sign_up(self.v1, b.id, actor=self.org)  # v1 still confirmed on A
        self.assertEqual(r.code, "overlap")
        r2 = svc.sign_up(self.v2, b.id, actor=self.org)  # v2 only waitlisted on A -> allowed
        self.assertTrue(r2.ok)

    def test_15_zone_lead_scope(self):
        s = self.shift()
        self.assertFalse(svc.set_capacity(self.other_lead, s.id, 5).ok)
        self.assertTrue(svc.set_capacity(self.lead, s.id, 5).ok)

    def test_16_rejections_are_audited(self):
        a, b = self.shift("A", 0), self.shift("B", 1)
        svc.sign_up(self.v1, a.id); svc.sign_up(self.v1, b.id)
        self.assertTrue(AuditLog.objects.filter(result="rejected", action="signup").exists())

    def test_17_past_shift_rejected(self):
        s = Shift.objects.create(event=self.event, zone=self.zone, title="old", start=timezone.now() - timedelta(hours=5),
                                 end=timezone.now() - timedelta(hours=2), capacity=2)
        self.assertEqual(svc.sign_up(self.v1, s.id).code, "past")

    def test_18_db_blocks_duplicate_active_signup(self):
        s = self.shift()
        Signup.objects.create(volunteer=self.v1, shift=s, status="confirmed")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Signup.objects.create(volunteer=self.v1, shift=s, status="waitlisted")

    def test_19_db_blocks_bad_times_and_capacity(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Shift.objects.create(event=self.event, zone=self.zone, title="x", start=self.t0, end=self.t0, capacity=1)

    def test_20_version_bumps_on_change(self):
        v = SystemState.current().version
        svc.sign_up(self.v1, self.shift().id)
        self.assertGreater(SystemState.current().version, v)


class ViewTests(Base):
    def login(self, u):
        c = Client(); c.login(username=u.username, password="pw-Test-12345"); return c

    def test_anonymous_redirected(self):
        self.assertEqual(Client().get(reverse("shifts")).status_code, 302)

    def test_volunteer_forbidden_from_staff_actions(self):
        s = self.shift(); c = self.login(self.v1)
        self.assertEqual(c.post(reverse("act_capacity", args=[s.id]), {"capacity": 9}).status_code, 403)
        self.assertEqual(c.get(reverse("audit")).status_code, 403)
        self.assertEqual(c.get(reverse("shift_new")).status_code, 403)

    def test_json_signup_and_conflict_status(self):
        a, b = self.shift("A", 0), self.shift("B", 1); c = self.login(self.v1)
        h = {"HTTP_X_REQUESTED_WITH": "fetch"}
        self.assertEqual(c.post(reverse("act_signup", args=[a.id]), **h).status_code, 200)
        r = c.post(reverse("act_signup", args=[b.id]), **h)
        self.assertEqual(r.status_code, 409); self.assertEqual(r.json()["code"], "overlap")

    def test_signup_requires_post(self):
        self.assertEqual(self.login(self.v1).get(reverse("act_signup", args=[self.shift().id])).status_code, 405)

    def test_csrf_enforced(self):
        c = Client(enforce_csrf_checks=True); c.login(username="v1", password="pw-Test-12345")
        self.assertEqual(c.post(reverse("act_signup", args=[self.shift().id])).status_code, 403)

    def test_server_side_filters(self):
        self.shift("Alpha"); self.shift("Beta", 10)
        r = self.login(self.v1).get(reverse("shifts_partial"), {"q": "Alp"})
        self.assertContains(r, "Alpha"); self.assertNotContains(r, "Beta")

    def test_empty_state(self):
        self.assertContains(self.login(self.v1).get(reverse("shifts_partial"), {"q": "zzz"}), "No shifts match")

    def test_pulse_and_health(self):
        c = self.login(self.v1)
        self.assertIn("version", c.get(reverse("pulse")).json())
        self.assertEqual(Client().get(reverse("pulse")).status_code, 401)
        self.assertEqual(Client().get(reverse("health")).status_code, 200)

    def test_assign_by_lead_checks_overlap(self):
        a, b = self.shift("A", 0), self.shift("B", 1); c = self.login(self.lead)
        svc.sign_up(self.v1, a.id)
        r = c.post(reverse("act_assign", args=[b.id]), {"volunteer": self.v1.id}, HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.json()["code"], "overlap")

    def test_dashboards_render_for_each_role(self):
        self.shift()
        for u in (self.v1, self.lead, self.org):
            self.assertEqual(self.login(u).get(reverse("dashboard")).status_code, 200)

    def test_create_shift_validates_times(self):
        c = self.login(self.org)
        r = c.post(reverse("shift_new"), {"event": self.event.id, "zone": self.zone.id, "title": "bad",
                   "start": "2030-01-01T10:00", "end": "2030-01-01T09:00", "capacity": 2, "required_skill": "general"})
        self.assertEqual(r.status_code, 200); self.assertFalse(Shift.objects.filter(title="bad").exists())


@skipUnless(connection.vendor == "postgresql", "Real row-lock race test needs PostgreSQL")
class ConcurrencyTests(TransactionTestCase):
    def test_parallel_last_seat(self):
        org = make_user("o", Profile.ORGANIZER); zone = Zone.objects.create(name="Z"); ev = Event.objects.create(title="E")
        t = timezone.now() + timedelta(days=2)
        s = Shift.objects.create(event=ev, zone=zone, title="S", start=t, end=t + timedelta(hours=2), capacity=1)
        users = [make_user(f"u{i}") for i in range(8)]
        def go(u):
            try: svc.sign_up(u, s.id)
            finally: connection.close()
        th = [threading.Thread(target=go, args=(u,)) for u in users]
        [x.start() for x in th]; [x.join() for x in th]
        self.assertEqual(Signup.objects.filter(shift=s, status="confirmed").count(), 1)
