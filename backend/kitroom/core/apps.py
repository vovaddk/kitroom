from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "kitroom.core"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from kitroom.core import checks, schema  # noqa: F401
