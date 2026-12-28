"""Work that repeats. `manage.py worker` runs it next to the e-mail queue."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from itertools import islice
from pathlib import Path

from django.conf import settings
from django.contrib.sessions.models import Session
from django.db.models import Q
from django.utils import timezone

from kitroom.core.models import JobRun, OutboxEmail
from kitroom.equipment.models import Asset, AssetState, ImportBatch, ImportStatus
from kitroom.leaving.services import end_access_after_last_day
from kitroom.people import messages
from kitroom.people.models import Role, User
from kitroom.tickets.models import Attachment, Ticket, TicketStatus
from kitroom.tickets.services import close_silent, path

log = logging.getLogger("kitroom.jobs")


def close_resolved_tickets() -> int:
    limit = timezone.now() - settings.RESOLVED_TICKET_CLOSES_AFTER
    ids = Ticket.objects.filter(status=TicketStatus.RESOLVED, resolved_at__lt=limit)
    count = 0
    for pk in ids.values_list("pk", flat=True):
        close_silent(pk)
        count += 1
    return count


def warn_about_overdue() -> int:
    """One e-mail per ticket and deadline: to the assignee, or to managers if there is none."""
    managers = list(User.objects.filter(role=Role.MANAGER, is_active=True))
    now = timezone.now()
    count = 0
    for ticket in Ticket.objects.overdue(now).select_related("assignee"):
        # A ticket can miss its first answer and, days later, its solution: two warnings.
        solution = ticket.resolve_due < now
        missed = "resolve" if solution else "response"
        due = ticket.resolve_due if solution else ticket.response_due
        for person in [ticket.assignee] if ticket.assignee else managers:
            messages.write(
                "ticket_overdue",
                person,
                path(ticket),
                dedupe_key=f"overdue:{ticket.pk}:{missed}:{due:%Y%m%d%H%M}:{person.pk}",
                number=ticket.pk,
                title=ticket.title,
            )
        count += 1
    return count


def warranty_digest() -> int:
    """Once a week, to every manager."""
    today = timezone.localdate()
    ending = (
        Asset.objects.filter(warranty_until__range=(today, today + timedelta(days=30)))
        .exclude(state__in=[AssetState.RETIRED, AssetState.LOST])
        .select_related("model")
        .order_by("warranty_until", "tag")
    )
    count = ending.count()
    if not count:
        return 0
    lines = [f"- {row.warranty_until}: {row.model} ({row.tag})" for row in ending[:50]]
    if count > len(lines):
        lines.append(f"... +{count - len(lines)}")
    year, week, _ = today.isocalendar()
    for manager in User.objects.filter(role=Role.MANAGER, is_active=True):
        messages.write(
            "warranty",
            manager,
            "/reports",
            dedupe_key=f"warranty:{year}-{week}:{manager.pk}",
            count=count,
            items="\n".join(lines),
        )
    return count


def clean_up() -> int:
    now = timezone.now()
    removed, _ = Session.objects.filter(expire_date__lt=now).delete()
    old, _ = OutboxEmail.objects.filter(
        Q(sent_at__lt=now - timedelta(days=90)) | Q(failed_at__lt=now - timedelta(days=90))
    ).delete()
    previews, _ = ImportBatch.objects.filter(
        status=ImportStatus.PREVIEW, created_at__lt=now - timedelta(days=7)
    ).delete()
    return removed + old + previews + _remove_orphan_files()


def _remove_orphan_files() -> int:
    """A file whose database row was rolled back stays on the disk. A day later it goes."""
    folder = Path(settings.MEDIA_ROOT) / "tickets"
    if not folder.is_dir():
        return 0
    day_ago = (timezone.now() - timedelta(days=1)).timestamp()
    old = (file for file in folder.iterdir() if file.is_file() and file.stat().st_mtime < day_ago)
    count = 0
    while batch := list(islice(old, 500)):
        names = {f"tickets/{file.name}": file for file in batch}
        known = set(Attachment.objects.filter(file__in=names).values_list("file", flat=True))
        for name, file in names.items():
            if name not in known:
                file.unlink(missing_ok=True)
                count += 1
    return count


JOBS: dict[str, tuple[timedelta, Callable[[], int]]] = {
    "end_access": (timedelta(minutes=5), end_access_after_last_day),
    "overdue": (timedelta(minutes=15), warn_about_overdue),
    "close_resolved": (timedelta(hours=1), close_resolved_tickets),
    "warranty": (timedelta(days=1), warranty_digest),
    "clean_up": (timedelta(days=1), clean_up),
}


def claim(name: str, every: timedelta) -> bool:
    """True for exactly one worker per interval: the UPDATE matches only once."""
    now = timezone.now()
    JobRun.objects.get_or_create(name=name)
    return bool(
        JobRun.objects.filter(name=name)
        .filter(Q(last_run_at=None) | Q(last_run_at__lte=now - every))
        .update(last_run_at=now)
    )


def run_due() -> None:
    for name, (every, job) in JOBS.items():
        if not claim(name, every):
            continue
        try:
            count = job()
        except Exception:
            # One broken job must not stop the others or the e-mails.
            log.exception("Job %s failed", name)
        else:
            log.info("Job %s: %d", name, count)
