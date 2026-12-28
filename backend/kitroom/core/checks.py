from typing import Any

from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def mail_goes_somewhere(**_: Any) -> list[Warning]:
    if settings.MAILERS["default"]["BACKEND"].endswith("LogEmailBackend"):
        return [
            Warning(
                "E-mails only go to the log, including links that set a password.",
                hint="Set KITROOM_SMTP_HOST.",
                id="kitroom.W001",
            )
        ]
    return []
