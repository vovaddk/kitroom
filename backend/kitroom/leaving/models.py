from __future__ import annotations

from django.db import models
from django.db.models import Q

from kitroom.core.clock import now
from kitroom.people.models import User


class OffboardingStatus(models.TextChoices):
    OPEN = "open"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Offboarding(models.Model):
    """A person leaves the company and gives everything back.

    What is still missing is not copied here. It is read from the open hand-overs of the person,
    so the list cannot differ from reality.
    """

    person = models.ForeignKey(User, on_delete=models.PROTECT, related_name="offboardings")
    last_day = models.DateField()
    status = models.CharField(
        max_length=10, choices=OffboardingStatus, default=OffboardingStatus.OPEN
    )
    note = models.CharField(max_length=500, blank=True)
    opened_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    opened_at = models.DateTimeField(default=now)
    closed_by = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="+")
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["last_day", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["person"], condition=Q(status="open"), name="one_open_offboarding"
            )
        ]

    def __str__(self) -> str:
        return f"{self.person_id} until {self.last_day}"
