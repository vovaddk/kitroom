from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from rest_framework.exceptions import ErrorDetail, ValidationError

from kitroom.core.errors import DomainError
from kitroom.equipment.models import Assignment
from kitroom.leaving.models import Offboarding, OffboardingStatus
from kitroom.people import messages
from kitroom.people.models import User
from kitroom.people.services import (
    end_access,
    keep_a_manager,
    lock_actor,
    lock_people,
    require_manage,
    with_managers,
)


def papers_of(offboarding: Offboarding) -> QuerySet[Assignment]:
    """Everything the person had to give back: open now, or settled since the leaving began."""
    return (
        Assignment.objects.filter(holder=offboarding.person_id)
        .filter(Q(closed_at=None) | Q(closed_at__gte=offboarding.opened_at))
        .filter(issued_at__lte=offboarding.closed_at or timezone.now())
    )


@transaction.atomic
def start(actor: User, *, person_id: int, last_day: date, note: str = "") -> Offboarding:
    actor, people = lock_actor(actor, person_id)
    person = people[person_id]
    if person.pk == actor.pk:
        raise DomainError("not_yourself", "A colleague has to do this for you.")
    # The last day ends the access, so this needs the same right as ending it for this role.
    require_manage(actor, person.role)
    if last_day < timezone.localdate(timezone=ZoneInfo(person.site.timezone)):
        raise ValidationError(
            {"last_day": [ErrorDetail("The last day is today or later.", code="in_the_past")]}
        )
    if Offboarding.objects.filter(person=person, status=OffboardingStatus.OPEN).exists():
        raise DomainError("already_leaving", "This person is already leaving.")
    offboarding = Offboarding.objects.create(
        person=person, last_day=last_day, note=note, opened_by=actor
    )
    papers = Assignment.objects.open().filter(holder=person).select_related("asset__model")
    items = "\n".join(f"- {paper.asset.model} ({paper.asset.tag})" for paper in papers)
    if items:
        messages.write("leaving", person, "/kit", day=last_day, items=items)
    return offboarding


def _lock(actor: User, offboarding_id: int) -> tuple[User, Offboarding, dict[int, User]]:
    person_id = Offboarding.objects.values_list("person_id", flat=True).get(pk=offboarding_id)
    actor, people = lock_actor(actor, *with_managers(person_id))
    offboarding = Offboarding.objects.select_for_update(no_key=True).get(pk=offboarding_id)
    if offboarding.status != OffboardingStatus.OPEN:
        raise DomainError("already_changed", "This is already finished.")
    return actor, offboarding, people


@transaction.atomic
def complete(actor: User, offboarding_id: int) -> Offboarding:
    """Finishes the leaving and ends access. Impossible while anything is missing."""
    actor, offboarding, people = _lock(actor, offboarding_id)
    person = people[offboarding.person_id]
    if person.pk == actor.pk:
        raise DomainError("not_yourself", "Another manager has to do this for you.")
    missing = Assignment.objects.open().filter(holder=person).select_related("asset")
    tags = [paper.asset.tag for paper in missing]
    if tags:
        raise DomainError(
            "items_missing", "Some equipment is not returned yet.", meta={"tags": tags}
        )
    if person.is_active:
        keep_a_manager(person, people)
        end_access(person, actor, reason="Offboarding completed")
    offboarding.status = OffboardingStatus.COMPLETED
    offboarding.closed_by = actor
    offboarding.closed_at = timezone.now()
    offboarding.save()
    return offboarding


@transaction.atomic
def cancel(actor: User, offboarding_id: int) -> Offboarding:
    actor, offboarding, _ = _lock(actor, offboarding_id)
    if offboarding.person_id == actor.pk:
        raise DomainError("not_yourself", "Another manager has to do this for you.")
    offboarding.status = OffboardingStatus.CANCELLED
    offboarding.closed_by = actor
    offboarding.closed_at = timezone.now()
    offboarding.save()
    return offboarding


def last_moment(offboarding: Offboarding) -> datetime:
    """Midnight after the last day, on the clock of the person's office."""
    zone = ZoneInfo(offboarding.person.site.timezone)
    return datetime.combine(offboarding.last_day + timedelta(days=1), time(), zone)


def end_access_after_last_day() -> int:
    """A repeating job. The equipment may still be missing; the access ends anyway."""
    ended = 0
    rows = Offboarding.objects.filter(
        status=OffboardingStatus.OPEN, person__is_active=True
    ).select_related("person__site")
    for row in rows:
        if timezone.now() < last_moment(row):
            continue
        with transaction.atomic():
            people = lock_people(with_managers(row.person_id))
            person = people[row.person_id]
            row.refresh_from_db(fields=["status", "last_day"])
            if row.status != OffboardingStatus.OPEN or timezone.now() < last_moment(row):
                continue
            try:
                keep_a_manager(person, people)
            except DomainError:
                continue
            end_access(person, None, reason="Last working day is over")
            ended += 1
    return ended
