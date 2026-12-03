from django.apps import AppConfig


class PlannerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "planner"

    def ready(self):
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_save
        from .models import Profile

        def make_profile(sender, instance, created, **kw):
            if created:
                Profile.objects.get_or_create(
                    user=instance, defaults={"role": Profile.ADMIN if instance.is_superuser else Profile.VOLUNTEER})

        post_save.connect(make_profile, sender=get_user_model(), dispatch_uid="vc_make_profile")
