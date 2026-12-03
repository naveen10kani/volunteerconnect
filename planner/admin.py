from django.contrib import admin
from . import models

for m in (models.Profile, models.Zone, models.VolunteerSkill, models.Event, models.Shift,
          models.Signup, models.Attendance, models.Announcement, models.AuditLog):
    admin.site.register(m)
