"""Hand-over and return.

Lock order: people, then assets by id, then assignments. The checks here exist to give a clear
answer; the guarantees themselves are in the database (see `triggers.sql` and the constraints).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ErrorDetail, ValidationError

from kitroom.core.errors import DomainError
from kitroom.equipment.models import (
    Asset,
    AssetState,
    Assignment,
    AssignmentStatus,
    Location,
    Movement,
    MovementKind,
    ReturnCondition,
)
from kitroom.leaving.models import Offboarding, OffboardingStatus
from kitroom.people import messages
from kitroom.people.models import Role, User
from kitroom.people.services import lock_actor

KIT_PATH = "/kit"


def constraint_of(error: IntegrityError) -> str:
    diagnostics = getattr(error.__cause__, "diag", None)
    return getattr(diagnostics, "constraint_name", None) or ""


def lock_assets(ids: Iterable[int]) -> dict[int, Asset]:
    rows = (
        Asset.objects.select_for_update(no_key=True, of=("self",))
        .select_related("model")
        .filter(pk__in=set(ids))
        .order_by("pk")
    )
    return {asset.pk: asset for asset in rows}


def record(
    asset: Asset,
    kind: MovementKind,
    actor: User | None,
    *,
    to_state: AssetState,
    to_holder_id: int | None = None,
    to_location_id: int | None = None,
    assignment: Assignment | None = None,
    note: str = "",
    changes: dict[str, list[str]] | None = None,
) -> Movement:
    """Adds one row to the history. The trigger moves the asset; the object here follows."""
    movement = Movement.objects.create(
        asset=asset,
        seq=asset.last_seq + 1,
        kind=kind,
        from_state=asset.state,
        to_state=to_state,
        from_holder_id=asset.holder_id,
        to_holder_id=to_holder_id,
        from_location_id=asset.location_id,
        to_location_id=to_location_id or asset.location_id,
        assignment=assignment,
        actor=actor,
        note=note,
        changes=changes or {},
    )
    asset.state = movement.to_state
    asset.holder_id = movement.to_holder_id
    asset.location_id = movement.to_location_id
    asset.last_seq = movement.seq
    return movement


def wrong_state(asset: Asset) -> DomainError:
    return DomainError(
        "wrong_state",
        f"This is not possible for {asset.tag} now.",
        meta={"tag": asset.tag, "state": asset.state},
    )


def _names(assets: Iterable[Asset]) -> str:
    return "\n".join(f"- {asset.model} ({asset.tag})" for asset in assets)


# --- Register and describe ---------------------------------------------------------------------


@transaction.atomic
def register(actor: User, data: dict[str, Any]) -> Asset:
    try:
        with transaction.atomic():
            asset = Asset.objects.create(**data)
    except IntegrityError as error:
        raise taken(error) from error
    record(asset, MovementKind.REGISTERED, actor, to_state=AssetState.IN_STOCK)
    return asset


def taken(error: IntegrityError) -> Exception:
    field = {"asset_tag_unique": "tag", "asset_serial_unique": "serial"}.get(constraint_of(error))
    if field is None:
        return error
    return ValidationError({field: [ErrorDetail("Already used by another item.", code="unique")]})


@transaction.atomic
def describe(actor: User, asset_id: int, changes: dict[str, Any]) -> Asset:
    """Corrects what a thing is. Where it is changes only through the other movements.

    A new number on an old laptop would otherwise hide which laptop it was, so the old and the new
    values go into the history.
    """
    actor, _ = lock_actor(actor)
    asset = lock_assets([asset_id])[asset_id]
    corrected: dict[str, list[str]] = {}
    for name, value in changes.items():
        before = getattr(asset, name)
        if before != value:
            corrected[name] = ["" if one is None else str(one) for one in (before, value)]
            setattr(asset, name, value)
    if not corrected:
        return asset
    try:
        with transaction.atomic():
            asset.save(update_fields=list(corrected))
    except IntegrityError as error:
        raise taken(error) from error
    record(
        asset,
        MovementKind.CORRECTED,
        actor,
        to_state=AssetState(asset.state),
        to_holder_id=asset.holder_id,
        changes=corrected,
    )
    return asset


# --- Hand-over ---------------------------------------------------------------------------------


@transaction.atomic
def issue(
    actor: User,
    *,
    holder_id: int,
    asset_ids: Sequence[int],
    note: str = "",
    ticket_id: int | None = None,
) -> list[Assignment]:
    """Offers things to a person. All of them or none: half a kit is worse than a clear error."""
    actor, people = lock_actor(actor, holder_id)
    holder = people[holder_id]
    if holder.pk == actor.pk:
        raise DomainError("not_yourself", "A colleague has to hand equipment over to you.")
    if not holder.is_active:
        raise DomainError("person_inactive", "This person's access has ended.")
    if holder.role == Role.AUDITOR:
        raise DomainError(
            "auditor_reads_only", "An auditor account only reads and cannot confirm equipment."
        )
    if Offboarding.objects.filter(person=holder, status=OffboardingStatus.OPEN).exists():
        raise DomainError("person_leaving", "This person is leaving and returns equipment now.")

    assets = lock_assets(asset_ids)
    if len(assets) != len(set(asset_ids)):
        raise ValidationError({"assets": [ErrorDetail("No such item.", code="does_not_exist")]})
    busy = [asset for asset in assets.values() if asset.state != AssetState.IN_STOCK]
    if busy:
        raise DomainError(
            "not_in_stock",
            "Some items are not in stock any more.",
            meta={"tags": [asset.tag for asset in busy]},
        )
    created = []
    for asset in assets.values():
        try:
            with transaction.atomic():
                assignment = Assignment.objects.create(
                    asset=asset,
                    holder=holder,
                    issued_by=actor,
                    issue_note=note,
                    ticket_id=ticket_id,
                )
        except IntegrityError as error:
            if constraint_of(error) != "one_open_assignment_per_asset":
                raise
            raise DomainError(
                "not_in_stock",
                "Some items are not in stock any more.",
                meta={"tags": [asset.tag]},
            ) from error
        record(
            asset,
            MovementKind.OFFERED,
            actor,
            to_state=AssetState.AWAITING,
            assignment=assignment,
            note=note,
        )
        created.append(assignment)
    messages.write(
        "offered", holder, KIT_PATH, actor=actor.full_name, items=_names(assets.values())
    )
    return created


def _lock(actor: User, assignment_id: int) -> tuple[User, Assignment, Asset]:
    """Locks actor, holder, asset and assignment in the common order and reads them again."""
    plain = Assignment.objects.only("holder_id", "asset_id").get(pk=assignment_id)
    actor, people = lock_actor(actor, plain.holder_id)
    asset = lock_assets([plain.asset_id])[plain.asset_id]
    assignment = Assignment.objects.select_for_update(no_key=True).get(pk=assignment_id)
    assignment.asset = asset
    assignment.holder = people[plain.holder_id]
    return actor, assignment, asset


def _expect(assignment: Assignment, *statuses: AssignmentStatus) -> None:
    if assignment.status not in statuses:
        raise DomainError(
            "already_changed",
            "This hand-over has changed in the meantime.",
            meta={"status": assignment.status},
        )


def _close(
    assignment: Assignment, status: AssignmentStatus, actor: User | None, note: str = ""
) -> None:
    assignment.status = status
    assignment.closed_at = timezone.now()
    assignment.closed_by = actor
    assignment.close_note = note
    assignment.save()


@transaction.atomic
def confirm(holder: User, assignment_ids: Sequence[int]) -> list[Assignment]:
    """The person says "yes, I have it"."""
    done = []
    asset_order = Assignment.objects.filter(pk__in=set(assignment_ids), holder=holder).order_by(
        "asset_id"
    )
    ids = list(asset_order.values_list("pk", flat=True))
    if len(ids) != len(set(assignment_ids)):
        raise DomainError("not_found", "There is no such hand-over.", status=404)
    for pk in ids:
        person, assignment, asset = _lock(holder, pk)
        _expect(assignment, AssignmentStatus.PENDING)
        assignment.status = AssignmentStatus.ACTIVE
        assignment.confirmed_at = timezone.now()
        assignment.save()
        record(
            asset,
            MovementKind.CONFIRMED,
            person,
            to_state=AssetState.ISSUED,
            to_holder_id=person.pk,
            assignment=assignment,
        )
        done.append(assignment)
    return done


@transaction.atomic
def decline(holder: User, assignment_id: int, reason: str) -> Assignment:
    person, assignment, asset = _lock(holder, assignment_id)
    _expect(assignment, AssignmentStatus.PENDING)
    _close(assignment, AssignmentStatus.DECLINED, person, reason)
    record(
        asset,
        MovementKind.DECLINED,
        person,
        to_state=AssetState.IN_STOCK,
        assignment=assignment,
        note=reason,
    )
    return assignment


@transaction.atomic
def cancel_offer(actor: User, assignment_id: int, reason: str) -> Assignment:
    actor, assignment, asset = _lock(actor, assignment_id)
    _expect(assignment, AssignmentStatus.PENDING)
    _close(assignment, AssignmentStatus.CANCELLED, actor, reason)
    record(
        asset,
        MovementKind.OFFER_CANCELLED,
        actor,
        to_state=AssetState.IN_STOCK,
        assignment=assignment,
        note=reason,
    )
    return assignment


# --- Return ------------------------------------------------------------------------------------


@transaction.atomic
def start_return(holder: User, assignment_id: int, note: str = "") -> Assignment:
    """The person says "I am giving it back". IT still has to say that it arrived."""
    person, assignment, asset = _lock(holder, assignment_id)
    _expect(assignment, AssignmentStatus.ACTIVE)
    assignment.status = AssignmentStatus.RETURNING
    assignment.holder_returned_at = timezone.now()
    assignment.return_note = note
    assignment.save()
    record(
        asset,
        MovementKind.RETURN_STARTED,
        person,
        to_state=AssetState.RETURNING,
        to_holder_id=asset.holder_id,
        assignment=assignment,
        note=note,
    )
    return assignment


@transaction.atomic
def stop_return(holder: User, assignment_id: int, reason: str = "") -> Assignment:
    """The person takes the return back, or disagrees with what IT recorded."""
    person, assignment, asset = _lock(holder, assignment_id)
    _expect(assignment, AssignmentStatus.RETURNING)
    if assignment.received_at is not None and not reason:
        raise ValidationError({"reason": [ErrorDetail("Say what is wrong.", code="required")]})
    assignment.status = AssignmentStatus.ACTIVE
    assignment.holder_returned_at = None
    assignment.received_at = None
    assignment.received_by = None
    assignment.condition = ""
    assignment.return_location = None
    assignment.return_note = ""
    assignment.save()
    record(
        asset,
        MovementKind.RETURN_STOPPED,
        person,
        to_state=AssetState.ISSUED,
        to_holder_id=asset.holder_id,
        assignment=assignment,
        note=reason,
    )
    return assignment


@transaction.atomic
def receive(
    actor: User, assignment_id: int, *, condition: str, location: Location, note: str = ""
) -> Assignment:
    """IT says "it is here, in this condition"."""
    actor, assignment, asset = _lock(actor, assignment_id)
    _expect(assignment, AssignmentStatus.ACTIVE, AssignmentStatus.RETURNING)
    if assignment.received_at is not None:
        raise DomainError("already_received", "The return is already recorded.")
    if assignment.holder_id == actor.pk:
        raise DomainError("not_yourself", "A colleague has to take your equipment back.")
    assignment.received_at = timezone.now()
    assignment.received_by = actor
    assignment.condition = condition
    assignment.return_location = location
    if note:
        assignment.return_note = note

    if assignment.holder_returned_at is not None:
        _complete(assignment, asset, actor)
    elif not assignment.holder.is_active:
        # Nobody can sign in to confirm. Say so on the paper instead of waiting for ever.
        assignment.unsigned_reason = "The person's access has already ended."
        _complete(assignment, asset, actor)
    else:
        assignment.status = AssignmentStatus.RETURNING
        assignment.save()
        record(
            asset,
            MovementKind.RETURN_STARTED,
            actor,
            to_state=AssetState.RETURNING,
            to_holder_id=asset.holder_id,
            assignment=assignment,
            note=note,
        )
        messages.write(
            "return_received",
            assignment.holder,
            KIT_PATH,
            actor=actor.full_name,
            items=str(asset.model),
            tag=asset.tag,
        )
    return assignment


@transaction.atomic
def confirm_return(holder: User, assignment_id: int) -> Assignment:
    person, assignment, asset = _lock(holder, assignment_id)
    _expect(assignment, AssignmentStatus.RETURNING)
    if assignment.received_at is None:
        raise DomainError("not_received", "IT has not recorded this return yet.")
    assignment.holder_returned_at = timezone.now()
    _complete(assignment, asset, person)
    return assignment


@transaction.atomic
def close_unsigned(actor: User, assignment_id: int, reason: str) -> Assignment:
    """A manager closes a received return that the person does not confirm."""
    actor, assignment, asset = _lock(actor, assignment_id)
    _expect(assignment, AssignmentStatus.RETURNING)
    if assignment.received_at is None:
        raise DomainError("not_received", "IT has not recorded this return yet.")
    if assignment.holder_id == actor.pk:
        raise DomainError("not_yourself", "Another manager has to do this for you.")
    assignment.unsigned_reason = reason
    _complete(assignment, asset, actor, reason)
    return assignment


def _complete(assignment: Assignment, asset: Asset, actor: User, note: str = "") -> None:
    location_id = assignment.return_location_id
    _close(assignment, AssignmentStatus.RETURNED, actor)
    record(
        asset,
        MovementKind.RETURNED,
        actor,
        to_state=AssetState.IN_STOCK,
        to_location_id=location_id,
        assignment=assignment,
        note=note or assignment.return_note,
    )
    if assignment.condition == ReturnCondition.DAMAGED:
        record(
            asset,
            MovementKind.REPAIR_STARTED,
            assignment.received_by,
            to_state=AssetState.IN_REPAIR,
            note=assignment.return_note,
        )


# --- Everything else that happens to a thing ---------------------------------------------------


@transaction.atomic
def relocate(actor: User, asset_id: int, location: Location, note: str = "") -> Asset:
    actor, _ = lock_actor(actor)
    asset = lock_assets([asset_id])[asset_id]
    if asset.state not in {AssetState.IN_STOCK, AssetState.IN_REPAIR, AssetState.ISSUED}:
        raise wrong_state(asset)
    if asset.location_id != location.pk:
        record(
            asset,
            MovementKind.RELOCATED,
            actor,
            to_state=AssetState(asset.state),
            to_holder_id=asset.holder_id,
            to_location_id=location.pk,
            note=note,
        )
    return asset


def _simple(
    actor: User,
    asset_id: int,
    kind: MovementKind,
    allowed: set[AssetState],
    to_state: AssetState,
    note: str,
    location: Location | None = None,
) -> Asset:
    actor, _ = lock_actor(actor)
    asset = lock_assets([asset_id])[asset_id]
    if asset.state not in allowed:
        raise wrong_state(asset)
    record(
        asset,
        kind,
        actor,
        to_state=to_state,
        to_location_id=location.pk if location else None,
        note=note,
    )
    return asset


@transaction.atomic
def start_repair(actor: User, asset_id: int, note: str) -> Asset:
    return _simple(
        actor,
        asset_id,
        MovementKind.REPAIR_STARTED,
        {AssetState.IN_STOCK},
        AssetState.IN_REPAIR,
        note,
    )


@transaction.atomic
def finish_repair(actor: User, asset_id: int, note: str) -> Asset:
    return _simple(
        actor,
        asset_id,
        MovementKind.REPAIR_FINISHED,
        {AssetState.IN_REPAIR},
        AssetState.IN_STOCK,
        note,
    )


@transaction.atomic
def mark_found(actor: User, asset_id: int, note: str, location: Location | None = None) -> Asset:
    return _simple(
        actor,
        asset_id,
        MovementKind.FOUND,
        {AssetState.LOST},
        AssetState.IN_STOCK,
        note,
        location,
    )


@transaction.atomic
def retire(actor: User, asset_id: int, note: str) -> Asset:
    return _simple(
        actor,
        asset_id,
        MovementKind.RETIRED,
        {AssetState.IN_STOCK, AssetState.IN_REPAIR, AssetState.LOST},
        AssetState.RETIRED,
        note,
    )


@transaction.atomic
def mark_lost(actor: User, asset_id: int, note: str) -> Asset:
    """Writes a thing off as lost. If somebody has it, their hand-over ends with it."""
    holder_id = Asset.objects.values_list("holder_id", flat=True).get(pk=asset_id)
    actor, _ = lock_actor(actor, *([holder_id] if holder_id else []))
    asset = lock_assets([asset_id])[asset_id]
    if asset.state not in {
        AssetState.IN_STOCK,
        AssetState.IN_REPAIR,
        AssetState.ISSUED,
        AssetState.RETURNING,
    }:
        raise wrong_state(asset)
    if asset.holder_id == actor.pk:
        raise DomainError("not_yourself", "A colleague has to write off what you hold.")
    assignment = (
        Assignment.objects.select_for_update(no_key=True).open().filter(asset=asset).first()
    )
    if assignment is not None:
        _close(assignment, AssignmentStatus.LOST, actor, note)
    record(
        asset,
        MovementKind.LOST,
        actor,
        to_state=AssetState.LOST,
        assignment=assignment,
        note=note,
    )
    return asset
