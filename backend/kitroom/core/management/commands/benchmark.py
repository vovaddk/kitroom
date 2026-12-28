from __future__ import annotations

import platform
from argparse import ArgumentParser
from time import perf_counter
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.test import Client
from django.test.utils import CaptureQueriesContext

from kitroom.core.demo import DOMAIN, load
from kitroom.equipment.models import Asset, Movement
from kitroom.people.models import User
from kitroom.tickets.models import Ticket

STAFF = [
    ("Equipment, first page", "/api/assets/"),
    ("Equipment, page 400", "/api/assets/?page=400&page_size=100"),
    ("Equipment, only issued", "/api/assets/?state=issued"),
    ("Search by a part of a serial number", "/api/assets/?q=A3F9"),
    ("Search by model and person", "/api/assets/?q=latitude+dovhan"),
    ("Search that finds nothing", "/api/assets/?q=zzzzqqq"),
    ("One thing by its label", "/api/assets/by-tag/{asset.tag}/"),
    ("Its history", "/api/assets/{asset.pk}/history/"),
    ("Hand-overs, first page", "/api/assignments/"),
    ("People, first page", "/api/people/"),
    ("Tickets, first page", "/api/tickets/"),
    ("Tickets, overdue", "/api/tickets/?overdue=true"),
    ("Tickets, search in the title", "/api/tickets/?q=flickers"),
    ("One ticket", "/api/tickets/{ticket}/"),
    ("Start page numbers", "/api/reports/desk/"),
    ("Warranty ends in 90 days", "/api/assets/?warranty_days=90"),
    ("Models that break often", "/api/reports/reliability/"),
]
OWN = [("Own equipment", "/api/my/kit/"), ("Own tickets", "/api/tickets/")]


class Command(BaseCommand):
    help = "Measures how fast the API answers on a big invented data set."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--people", type=int, default=500)
        parser.add_argument("--assets", type=int, default=40_000)
        parser.add_argument("--tickets", type=int, default=30_000)
        parser.add_argument("--runs", type=int, default=40)

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("This fills the database with invented data. Needs KITROOM_DEBUG=1.")
        manager = User.objects.filter(email=f"manager@{DOMAIN}").first()
        if manager is None:
            raise CommandError("Run seed_demo first.")
        if not Asset.objects.filter(tag="LD-000001").exists():
            began = perf_counter()
            with transaction.atomic():
                load.fill(
                    manager.pk,
                    people=options["people"],
                    assets=options["assets"],
                    tickets=options["tickets"],
                )
            with connection.cursor() as cursor:
                cursor.execute("VACUUM ANALYZE")
            self.stderr.write(f"Data written in {perf_counter() - began:.0f} s.")
        self.report(manager, options["runs"])

    def report(self, manager: User, runs: int) -> None:
        with connection.cursor() as cursor:
            cursor.execute("SHOW server_version")
            version = cursor.fetchone()[0]
        self.stdout.write(
            f"{Asset.objects.count()} assets, {Movement.objects.count()} movements, "
            f"{Ticket.objects.count()} tickets, {User.objects.count()} people. "
            f"PostgreSQL {version}, Python {platform.python_version()}, {runs} requests each.\n\n"
            "| What | Median, ms | 95 %, ms | Database queries |\n|---|---:|---:|---:|"
        )
        holder = User.objects.filter(email__startswith="load").order_by("pk")[0]
        things = Asset.objects.filter(tag__startswith="LD-")
        asset = things[things.count() // 2]
        ticket = Ticket.objects.order_by("-pk")[0].pk
        for user, pages in ((manager, STAFF), (holder, OWN)):
            client = Client(SERVER_NAME="localhost")
            client.force_login(user)
            for name, path in pages:
                self.measure(client, name, path.format(asset=asset, ticket=ticket), runs)

    def measure(self, client: Client, name: str, path: str, runs: int) -> None:
        with CaptureQueriesContext(connection) as captured:
            answer = client.get(path)
        queries = len(captured)
        if answer.status_code != 200:
            raise CommandError(f"{path} answered {answer.status_code}")
        times = []
        # The query log of the debug mode would be measured too.
        connection.force_debug_cursor = False
        settings.DEBUG = False
        for _ in range(runs):
            began = perf_counter()
            client.get(path)
            times.append((perf_counter() - began) * 1000)
        settings.DEBUG = True
        times.sort()
        self.stdout.write(
            f"| {name} | {times[len(times) // 2]:.0f} | {times[int(len(times) * 0.95)]:.0f} "
            f"| {queries} |"
        )
