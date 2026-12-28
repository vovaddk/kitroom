from typing import Any

from django.core.management.base import BaseCommand, CommandError

from kitroom.equipment.ledger import differences


class Command(BaseCommand):
    help = "Replays the history of all equipment and compares it with the present state."

    def handle(self, *args: Any, **options: Any) -> None:
        found = differences()
        for row in found:
            self.stdout.write(f"{row.tag}: {row.problem}")
        if found:
            raise CommandError(f"{len(found)} differences")
        self.stdout.write("The history and the present state agree.")
