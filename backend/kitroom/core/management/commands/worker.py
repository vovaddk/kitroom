import signal
import threading
from argparse import ArgumentParser
from typing import Any

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from kitroom.core.jobs import run_due
from kitroom.core.mail import send_next


class Command(BaseCommand):
    help = "Sends queued e-mails and runs repeating jobs. Several workers may run at once."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--once", action="store_true", help="Do what is due now and stop.")
        parser.add_argument("--pause", type=float, default=3.0, help="Seconds between rounds.")

    def handle(self, *args: Any, **options: Any) -> None:
        stop = threading.Event()
        if not options["once"]:
            for name in (signal.SIGINT, signal.SIGTERM):
                signal.signal(name, lambda *_: stop.set())
        while True:
            run_due()
            while not stop.is_set() and send_next():
                pass
            if options["once"] or stop.wait(options["pause"]):
                return
            close_old_connections()
