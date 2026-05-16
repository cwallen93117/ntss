from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'ntss.core'
    verbose_name = 'NTSS Core'

    def ready(self):
        # Wire post_save signal that auto-creates a Profile per User
        from . import signals  # noqa: F401
