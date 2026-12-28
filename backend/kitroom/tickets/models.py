from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Upper

from kitroom.core.clock import now
from kitroom.people.models import User


class TicketKind(models.TextChoices):
    PROBLEM = "problem"
    REQUEST = "request"


class Priority(models.TextChoices):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class TicketStatus(models.TextChoices):
    NEW = "new"
    IN_PROGRESS = "in_progress"
    WAITING = "waiting"  # IT waits for an answer of the person; the deadline stands still.
    RESOLVED = "resolved"
    CLOSED = "closed"
    CANCELLED = "cancelled"


OPEN_TICKET = [TicketStatus.NEW, TicketStatus.IN_PROGRESS, TicketStatus.WAITING]


class SlaPolicy(models.Model):
    """How fast IT promises to answer and to solve, in minutes of working time."""

    priority = models.CharField(max_length=10, choices=Priority, primary_key=True)
    response_minutes = models.PositiveIntegerField()
    resolve_minutes = models.PositiveIntegerField()

    class Meta:
        verbose_name_plural = "SLA policies"
        constraints = [
            models.CheckConstraint(
                condition=Q(response_minutes__gt=0, resolve_minutes__gte=F("response_minutes")),
                name="sla_minutes_sensible",
            )
        ]

    def __str__(self) -> str:
        return self.priority


class TicketQuerySet(models.QuerySet["Ticket"]):
    def visible_to(self, user: User) -> TicketQuerySet:
        return self if user.reads_everything else self.filter(requester=user)

    def open(self) -> TicketQuerySet:
        return self.filter(status__in=OPEN_TICKET)

    def overdue(self, now: datetime) -> TicketQuerySet:
        """Open and past a deadline. While IT waits for the person, the clock does not run."""
        return self.filter(
            Q(status=TicketStatus.WAITING, resolve_due__lt=F("paused_at"))
            | Q(status__in=[TicketStatus.NEW, TicketStatus.IN_PROGRESS], resolve_due__lt=now)
            | Q(
                status__in=[TicketStatus.NEW, TicketStatus.IN_PROGRESS],
                first_response_at__isnull=True,
                response_due__lt=now,
            )
        )


class Ticket(models.Model):
    requester = models.ForeignKey(User, on_delete=models.PROTECT, related_name="tickets")
    assignee = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True, related_name="assigned_tickets"
    )
    kind = models.CharField(max_length=10, choices=TicketKind)
    title = models.CharField(max_length=160)
    description = models.TextField(max_length=5000)
    asset = models.ForeignKey(
        "equipment.Asset", on_delete=models.PROTECT, null=True, blank=True, related_name="tickets"
    )
    category = models.ForeignKey(
        "equipment.Category", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    priority = models.CharField(max_length=10, choices=Priority, default=Priority.NORMAL)
    status = models.CharField(max_length=12, choices=TicketStatus, default=TicketStatus.NEW)
    created_at = models.DateTimeField(default=now)

    # Deadlines. They are always created_at + the promise + paused time, in working time.
    response_due = models.DateTimeField()
    resolve_due = models.DateTimeField()
    first_response_at = models.DateTimeField(null=True, blank=True)
    paused_at = models.DateTimeField(null=True, blank=True)
    paused_for = models.DurationField(default=timedelta)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    objects = TicketQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status="waiting", paused_at__isnull=False)
                | (~Q(status="waiting") & Q(paused_at__isnull=True)),
                name="ticket_paused_while_waiting",
            ),
            models.CheckConstraint(
                condition=~Q(status__in=["resolved"]) | Q(resolved_at__isnull=False),
                name="ticket_resolved_has_date",
            ),
        ]
        indexes = [
            models.Index(fields=["requester", "-id"], name="ticket_by_requester"),
            models.Index(fields=["assignee", "-id"], name="ticket_by_assignee"),
            models.Index(fields=["asset", "-created_at"], name="ticket_by_asset"),
            models.Index(
                fields=["resolve_due"],
                name="ticket_open_by_due",
                condition=Q(status__in=["new", "in_progress", "waiting"]),
            ),
            GinIndex(OpClass(Upper("title"), name="gin_trgm_ops"), name="ticket_title_search"),
        ]

    def __str__(self) -> str:
        return f"#{self.pk} {self.title}"

    def is_overdue(self, now: datetime) -> bool:
        if self.status == TicketStatus.WAITING:
            return self.paused_at is not None and self.resolve_due < self.paused_at
        if self.status in {TicketStatus.NEW, TicketStatus.IN_PROGRESS}:
            unanswered = self.first_response_at is None and self.response_due < now
            return unanswered or self.resolve_due < now
        return False


class Comment(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="comments")
    author = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    body = models.TextField(max_length=5000)
    # An internal note. An employee must never learn that it exists. IT and the auditor read all
    # tickets, also when they opened one themselves.
    internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=now)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["ticket", "created_at"], name="comment_by_ticket")]

    def __str__(self) -> str:
        return f"Comment {self.pk}"


def attachment_path(attachment: Attachment, filename: str) -> str:
    """The name on disk is random. The name the person gave is only kept in the database."""
    return f"tickets/{uuid.uuid4().hex}"


class Attachment(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="attachments")
    # Belongs to a comment, or to the ticket itself. A file of an internal note is internal.
    comment = models.ForeignKey(
        Comment, on_delete=models.PROTECT, null=True, blank=True, related_name="attachments"
    )
    uploaded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=150)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField()
    file = models.FileField(upload_to=attachment_path)
    created_at = models.DateTimeField(default=now)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return self.name


class TicketEventKind(models.TextChoices):
    STATUS = "status"
    ASSIGNEE = "assignee"
    PRIORITY = "priority"


class TicketEvent(models.Model):
    """What changed in a ticket. Append-only, like the history of equipment."""

    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="+")
    kind = models.CharField(max_length=10, choices=TicketEventKind)
    before = models.CharField(max_length=120, blank=True)
    after = models.CharField(max_length=120, blank=True)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=now)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.kind}: {self.before} -> {self.after}"
