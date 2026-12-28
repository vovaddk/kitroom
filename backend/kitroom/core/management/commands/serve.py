from argparse import ArgumentParser
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from waitress import serve

from config.wsgi import application


def limits_and_proxies() -> dict[str, Any]:
    """Options for Waitress that follow from the settings."""
    megabyte = 1024 * 1024
    options: dict[str, Any] = {
        "ident": "",
        # Refused before Python sees the request. The exact limits are checked in the views.
        "max_request_body_size": settings.FILES_PER_REQUEST * settings.ATTACHMENT_MAX_BYTES
        + megabyte,
    }
    if settings.PROXIES:
        options |= {
            "trusted_proxy": settings.PROXY_ADDRESS,
            "trusted_proxy_count": settings.PROXIES,
            "trusted_proxy_headers": {"x-forwarded-for", "x-forwarded-proto"},
        }
    return options


class Command(BaseCommand):
    help = "Runs the application with the Waitress server (Linux, macOS and Windows)."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, default=8000)
        parser.add_argument("--threads", type=int, default=8)

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(f"http://{options['host']}:{options['port']}")
        serve(
            application,
            host=options["host"],
            port=options["port"],
            threads=options["threads"],
            **limits_and_proxies(),
        )
