from argparse import ArgumentParser
from typing import Any

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone

from kitroom.core.demo import DOMAIN, PASSWORD, Demo
from kitroom.people.models import User


class Command(BaseCommand):
    help = "Fills an empty database with an invented company."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--reset", action="store_true", help="Delete everything first. Only with KITROOM_DEBUG."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["reset"]:
            if not settings.DEBUG:
                raise CommandError("--reset works only with KITROOM_DEBUG=1.")
            # The history cannot be deleted row by row, so the whole schema goes.
            with connection.cursor() as cursor:
                cursor.execute("DROP SCHEMA public CASCADE")
                cursor.execute("CREATE SCHEMA public")
        call_command("migrate", verbosity=0)
        if User.objects.exists():
            raise CommandError("The database is not empty. Use --reset to start again.")
        Demo(timezone.now().replace(microsecond=0)).build()
        self.stdout.write(f"Accounts (password {PASSWORD}):")
        for name in ("employee", "technician", "manager", "auditor"):
            self.stdout.write(f"  {name}@{DOMAIN}")
