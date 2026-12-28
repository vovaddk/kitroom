from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone

from kitroom.core.errors import DomainError
from kitroom.people import messages
from kitroom.people.models import Role, User
from kitroom.people.services import lock_actor
from kitroom.tickets.files import check_upload
from kitroom.tickets.models import (
    Attachment,
    Comment,
    Priority,
    SlaPolicy,
    Ticket,
    TicketEvent,
    TicketEventKind,
    TicketStatus,
)
from kitroom.tickets.worktime import NoWorkingTimeError, WorkCalendar, calendar_of

S = TicketStatus

# Who may move a ticket from where to where. Anything that is not here is refused.
IT_STEPS: dict[str, set[str]] = {
    S.NEW: {S.IN_PROGRESS, S.CANCELLED},
    S.IN_PROGRESS: {S.WAITING, S.RESOLVED, S.CANCELLED},
    S.WAITING: {S.IN_PROGRESS, S.RESOLVED, S.CANCELLED},
    S.RESOLVED: {S.IN_PROGRESS, S.CLOSED},
    S.CLOSED: set(),
    S.CANCELLED: set(),
}
REQUESTER_STEPS: dict[str, set[str]] = {
    S.NEW: {S.CANCELLED},
    S.IN_PROGRESS: {S.CANCELLED},
    S.WAITING: {S.CANCELLED},
    S.RESOLVED: {S.IN_PROGRESS, S.CLOSED},
    S.CLOSED: set(),
    S.CANCELLED: set(),
}
# Steps that make no sense without an explanation.
NEEDS_NOTE = {S.WAITING, S.CANCELLED}


def next_steps(ticket: Ticket, user: User) -> list[str]:
    steps: set[str] = set()
    if user.is_it:
        steps |= IT_STEPS[ticket.status]
    if ticket.requester_id == user.pk and user.role != Role.AUDITOR:
        steps |= REQUESTER_STEPS[ticket.status]
    return [status for status in S.values if status in steps]


def path(ticket: Ticket) -> str:
    return f"/tickets/{ticket.pk}"


def _due(calendar: WorkCalendar, start: datetime, amount: timedelta) -> datetime:
    try:
        return calendar.add(start, amount)
    except NoWorkingTimeError as error:
        raise DomainError(
            "no_working_time", "This office has no working hours in its calendar."
        ) from error


def set_deadlines(ticket: Ticket) -> None:
    policy = SlaPolicy.objects.get(priority=ticket.priority)
    calendar = calendar_of(ticket.requester.site)
    ticket.response_due = _due(
        calendar, ticket.created_at, timedelta(minutes=policy.response_minutes)
    )
    ticket.resolve_due = _due(
        calendar,
        ticket.created_at,
        timedelta(minutes=policy.resolve_minutes) + ticket.paused_for,
    )


def _event(
    ticket: Ticket,
    kind: TicketEventKind,
    actor: User | None,
    before: str,
    after: str,
    note: str = "",
) -> None:
    TicketEvent.objects.create(
        ticket=ticket, kind=kind, actor=actor, before=before, after=after, note=note
    )


def lock_ticket(ticket_id: int) -> Ticket:
    return (
        Ticket.objects.select_for_update(no_key=True, of=("self",))
        .select_related("requester__site", "assignee")
        .get(pk=ticket_id)
    )


@transaction.atomic
def open_ticket(actor: User, *, requester: User, data: dict[str, Any]) -> Ticket:
    actor, _ = lock_actor(actor)
    asset = data.get("asset")
    if not actor.is_it:
        if requester.pk != actor.pk:
            raise DomainError("not_found", "There is no such person.", status=404)
        if data.get("priority") == Priority.URGENT:
            raise DomainError("urgent_by_it", "Only IT can mark a ticket as urgent.", status=403)
    if asset is not None and asset.holder_id != requester.pk and not actor.is_it:
        # The same answer as for a thing that does not exist.
        raise DomainError("not_your_item", "This item is not in your kit.", status=404)
    ticket = Ticket(requester=requester, **data)
    set_deadlines(ticket)
    ticket.save()
    _event(ticket, TicketEventKind.STATUS, actor, "", S.NEW)
    return ticket


def _move(ticket: Ticket, status: str, actor: User | None, note: str = "") -> None:
    """Changes the status of a locked ticket with everything that depends on it."""
    now = timezone.now()
    before = ticket.status
    if before == S.WAITING and ticket.paused_at is not None:
        calendar = calendar_of(ticket.requester.site)
        ticket.paused_for += calendar.between(ticket.paused_at, now)
        ticket.paused_at = None
        set_deadlines(ticket)
    if status == S.WAITING:
        ticket.paused_at = now
    if status == S.RESOLVED:
        ticket.resolved_at = now
    if before == S.RESOLVED and status == S.IN_PROGRESS:
        # The time while everybody thought it was solved does not count against IT.
        if ticket.resolved_at is not None:
            calendar = calendar_of(ticket.requester.site)
            ticket.paused_for += calendar.between(ticket.resolved_at, now)
            set_deadlines(ticket)
        ticket.resolved_at = None
    if status in {S.CLOSED, S.CANCELLED}:
        ticket.closed_at = now
    ticket.status = status
    ticket.save()
    _event(ticket, TicketEventKind.STATUS, actor, before, status, note)
    if actor is None or actor.pk != ticket.requester_id:
        messages.write(
            "ticket_status",
            ticket.requester,
            path(ticket),
            number=ticket.pk,
            title=ticket.title,
            status=status,
        )


def _answered(ticket: Ticket, actor: User) -> None:
    if ticket.first_response_at is None and actor.is_it and actor.pk != ticket.requester_id:
        ticket.first_response_at = timezone.now()


@transaction.atomic
def move(actor: User, ticket_id: int, status: str, note: str = "") -> Ticket:
    actor, _ = lock_actor(actor)
    ticket = lock_ticket(ticket_id)
    if status not in next_steps(ticket, actor):
        raise DomainError(
            "step_not_allowed",
            "This step is not possible now.",
            meta={"from": ticket.status, "to": status, "allowed": next_steps(ticket, actor)},
        )
    if status in NEEDS_NOTE and not note:
        raise DomainError("note_required", "Explain why.", status=400)
    if status == S.IN_PROGRESS and ticket.assignee_id is None and actor.is_it:
        _set_assignee(ticket, actor, actor)
    _answered(ticket, actor)
    _move(ticket, status, actor, note)
    return ticket


def _set_assignee(ticket: Ticket, assignee: User | None, actor: User | None) -> None:
    before = ticket.assignee.full_name if ticket.assignee else ""
    ticket.assignee = assignee
    after = assignee.full_name if assignee else ""
    _event(ticket, TicketEventKind.ASSIGNEE, actor, before, after)


def release_tickets(person: User, actor: User | None) -> int:
    """Puts the open tickets of somebody who no longer works in IT back into the queue.

    The caller has locked the person. Without this the tickets would wait for nobody, or their
    titles would still be mailed to a person who may not read them any more.
    """
    ids = Ticket.objects.open().filter(assignee=person).order_by("pk").values_list("pk", flat=True)
    released = 0
    for pk in list(ids):
        ticket = lock_ticket(pk)
        if ticket.assignee_id == person.pk and ticket.status not in {S.CLOSED, S.CANCELLED}:
            _set_assignee(ticket, None, actor)
            ticket.save(update_fields=["assignee"])
            released += 1
    return released


@transaction.atomic
def assign(actor: User, ticket_id: int, assignee_id: int | None) -> Ticket:
    actor, people = lock_actor(actor, *([assignee_id] if assignee_id else []))
    assignee = people[assignee_id] if assignee_id else None
    if assignee is not None and not (assignee.is_it and assignee.is_active):
        raise DomainError("not_it", "Tickets are assigned to people from IT.")
    ticket = lock_ticket(ticket_id)
    if ticket.status in {S.CLOSED, S.CANCELLED}:
        raise DomainError("ticket_closed", "The ticket is closed.")
    if ticket.assignee_id == assignee_id:
        return ticket
    _set_assignee(ticket, assignee, actor)
    ticket.save()
    if assignee is not None and assignee.pk != actor.pk:
        messages.write(
            "ticket_assigned",
            assignee,
            path(ticket),
            actor=actor.full_name,
            number=ticket.pk,
            title=ticket.title,
        )
    return ticket


@transaction.atomic
def set_priority(actor: User, ticket_id: int, priority: str) -> Ticket:
    actor, _ = lock_actor(actor)
    ticket = lock_ticket(ticket_id)
    if ticket.status in {S.CLOSED, S.CANCELLED, S.RESOLVED}:
        raise DomainError("ticket_closed", "The ticket is closed.")
    if ticket.priority == priority:
        return ticket
    before, ticket.priority = ticket.priority, priority
    set_deadlines(ticket)
    ticket.save()
    _event(ticket, TicketEventKind.PRIORITY, actor, before, priority)
    return ticket


def _attach(
    ticket: Ticket, comment: Comment | None, actor: User, uploads: list[UploadedFile[Any]]
) -> None:
    internal = comment is not None and comment.internal
    present = ticket.attachments.filter(comment__internal=True)
    if not internal:
        # Counted apart, or the limit would tell the requester that hidden files exist.
        present = ticket.attachments.exclude(comment__internal=True)
    if present.count() + len(uploads) > settings.ATTACHMENTS_PER_TICKET:
        raise DomainError(
            "too_many_files",
            "This ticket has too many files.",
            meta={"limit": settings.ATTACHMENTS_PER_TICKET},
        )
    # All files are checked before the first one is written.
    checked = [check_upload(upload) for upload in uploads]
    for raw, content_type, name in checked:
        attachment = Attachment(
            ticket=ticket,
            comment=comment,
            uploaded_by=actor,
            name=name,
            content_type=content_type,
            size=len(raw),
        )
        attachment.file.save(name, ContentFile(raw), save=False)
        storage, stored = attachment.file.storage, attachment.file.name
        try:
            attachment.save()
        except Exception:
            storage.delete(str(stored))
            raise


@transaction.atomic
def attach_to_ticket(actor: User, ticket_id: int, uploads: list[UploadedFile[Any]]) -> Ticket:
    """Files of the ticket itself. Only the one who opened it adds them."""
    actor, _ = lock_actor(actor)
    ticket = lock_ticket(ticket_id)
    if ticket.status in {S.CLOSED, S.CANCELLED}:
        raise DomainError("ticket_closed", "The ticket is closed.")
    _attach(ticket, None, actor, uploads)
    return ticket


@transaction.atomic
def comment(
    actor: User,
    ticket_id: int,
    *,
    body: str,
    internal: bool = False,
    uploads: list[UploadedFile[Any]] | None = None,
) -> Comment:
    actor, _ = lock_actor(actor)
    ticket = lock_ticket(ticket_id)
    if internal and not actor.is_it:
        raise DomainError("internal_by_it", "Only IT writes internal notes.", status=403)
    if ticket.status in {S.CLOSED, S.CANCELLED}:
        raise DomainError("ticket_closed", "The ticket is closed.")
    created = Comment.objects.create(ticket=ticket, author=actor, body=body, internal=internal)
    _attach(ticket, created, actor, uploads or [])
    if internal:
        # Nothing the requester can see may change: no date, no status, no e-mail.
        return created

    _answered(ticket, actor)
    if actor.pk == ticket.requester_id and ticket.status == S.WAITING:
        _move(ticket, S.IN_PROGRESS, actor)
    else:
        ticket.save()
    receiver = ticket.assignee if actor.pk == ticket.requester_id else ticket.requester
    if receiver is not None:
        messages.write(
            "ticket_reply",
            receiver,
            path(ticket),
            actor=actor.full_name,
            number=ticket.pk,
            title=ticket.title,
        )
    return created


@transaction.atomic
def close_silent(ticket_id: int) -> None:
    """Closes a solved ticket that nobody has reopened."""
    ticket = lock_ticket(ticket_id)
    if ticket.status == S.RESOLVED:
        _move(ticket, S.CLOSED, None)
