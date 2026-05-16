"""
post_save on auth.User auto-creates a Profile so we never end up with a
User that has no Profile attached. Without this guard, request.user.profile
raises Profile.DoesNotExist for any existing user (including the legacy
`admin` superuser created before the Profile model existed).
"""
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, **kwargs):
    if created:
        from .models import Profile
        Profile.objects.get_or_create(user=instance)
