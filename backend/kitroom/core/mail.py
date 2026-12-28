import logging
from collections.abc import Sequence
from datetime import timedelta

from django.core.mail import EmailMessage, send_mail
from django.core.mail.backends.base import BaseEmailBackend
from django.db import transaction
from django.utils import timezone

from kitroom.core.models import OutboxEmail

log = logging.getLogger("kitroom.mail")

MAX_ATTEMPTS = 6


class LogEmailBackend(BaseEmailBackend):
    """Writes e-mails to the log and sends nothing. For local work."""

    def send_messages(self, email_messages: Sequence[EmailMessage]) -> int:
        for message in email_messages:
            log.info("To %s: %s\n%s", ", ".join(message.to), message.subject, message.body)
        return len(email_messages)


def queue(*, to: str, subject: str, body: str, dedupe_key: str | None = None) -> None:
    subject = " ".join(subject.split())[:250]
    OutboxEmail.objects.bulk_create(
        [OutboxEmail(recipient=to, subject=subject, body=body, dedupe_key=dedupe_key)],
        ignore_conflicts=dedupe_key is not None,
    )


def send_next() -> bool:
    """Sends one waiting e-mail. Returns False when there is nothing to send.

    SKIP LOCKED lets several workers share the queue. A worker that dies in the middle releases
    its row, so an e-mail can be sent twice in that rare case but is never lost.
    """
    with transaction.atomic():
        email = (
            OutboxEmail.objects.select_for_update(skip_locked=True)
            .filter(sent_at=None, failed_at=None, send_after__lte=timezone.now())
            .order_by("send_after", "id")
            .first()
        )
        if email is None:
            return False
        email.attempts += 1
        try:
            send_mail(email.subject, email.body, None, [email.recipient])
        except Exception as error:
            log.warning("E-mail %s failed: %s", email.pk, type(error).__name__)
            email.last_error = f"{type(error).__name__}: {error}"[:500]
            if email.attempts >= MAX_ATTEMPTS:
                email.failed_at = timezone.now()
                email.body = ""  # Nobody will send it, and it may hold a link that still works.
            else:
                email.send_after = timezone.now() + timedelta(minutes=2**email.attempts)
        else:
            email.sent_at = timezone.now()
            # Links that set a password must not stay readable in the database.
            email.body = ""
            email.last_error = ""
        email.save()
        return True
