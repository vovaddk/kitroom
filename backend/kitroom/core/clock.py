from datetime import datetime

from django.utils import timezone


def now() -> datetime:
    """Default of all date columns. Unlike a direct `default=timezone.now`, it follows a clock
    that was replaced for a while, as tests and the demo data do."""
    return timezone.now()
