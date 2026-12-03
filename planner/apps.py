from django.apps import AppConfig


def make_profile(sender, instance, created, **kwargs):
    """Give every new user a Profile (role + display name).

    Defined at module level (and connected with weak=False) so the receiver
    stays alive for the process lifetime -- a handler defined inside
    ``ready()`` is a closure that gets garbage-collected, silently killing
    the signal.
    """
    if not created:
        return
    from .models import Profile  # imported here: models aren't ready at module import

    Profile.objects.get_or_create(
        user=instance,
        defaults={"role": Profile.ADMIN if instance.is_superuser else Profile.VOLUNTEER},
    )


class PlannerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "planner"

    def ready(self):
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_save

        post_save.connect(
            make_profile,
            sender=get_user_model(),
            dispatch_uid="vc_make_profile",
            weak=False,
        )
