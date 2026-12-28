from django.db import models
from django.db.models import Q

from kitroom.core.clock import now


class OutboxEmail(models.Model):
    """An e-mail that is written in the same transaction as the change it tells about.

    If the change rolls back, the e-mail does too. The worker sends it afterwards.
    """

    recipient = models.EmailField()
    subject = models.CharField(max_length=250)
    body = models.TextField()
    # The same key is never queued twice, so a repeated reminder job sends one reminder.
    dedupe_key = models.CharField(max_length=200, null=True, blank=True, unique=True)
    created_at = models.DateTimeField(default=now)
    send_after = models.DateTimeField(default=now)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=500, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["send_after"],
                name="outbox_waiting",
                condition=Q(sent_at__isnull=True, failed_at__isnull=True),
            )
        ]

    def __str__(self) -> str:
        return f"{self.subject} -> {self.recipient}"


class JobRun(models.Model):
    """When a repeating job ran last. The row lock keeps two workers from running it together."""

    name = models.CharField(max_length=60, primary_key=True)
    last_run_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return self.name
