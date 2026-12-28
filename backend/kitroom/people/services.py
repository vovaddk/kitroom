"""Everything that gives or takes away access.

Lock order in the whole project: people first, then equipment by id, then the rest. Locks use
FOR NO KEY UPDATE, so they do not stand in the way of foreign keys that point to the row.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ErrorDetail, ValidationError

from kitroom.core.errors import DomainError
from kitroom.people import messages
from kitroom.people.models import (
    AccessEvent,
    AccessEventKind,
    ApiToken,
    Invitation,
    Role,
    Site,
    User,
    digest,
    new_secret,
)

TOKENS_PER_PERSON = 10


def lock_people(ids: Iterable[int]) -> dict[int, User]:
    rows = User.objects.select_for_update(no_key=True).filter(pk__in=set(ids)).order_by("pk")
    return {user.pk: user for user in rows}


def lock_actor(actor: User, *also: int) -> tuple[User, dict[int, User]]:
    """Locks the acting person too and checks again that they still may act.

    Without this, somebody whose access ends right now could still finish handing out an
    invitation or a token in a request that started a moment earlier. The version also stops
    requests of an old session after the password has changed.
    """
    people = lock_people([actor.pk, *also])
    fresh = people.get(actor.pk)
    if (
        fresh is None
        or not fresh.is_active
        or fresh.role != actor.role
        or fresh.access_version != actor.access_version
    ):
        raise DomainError("access_changed", "Your access has changed. Sign in again.", status=403)
    return fresh, people


def _log(kind: AccessEventKind, person: User, actor: User | None, **data: Any) -> None:
    AccessEvent.objects.create(kind=kind, person=person, actor=actor, data=data)


def _may_manage(actor: User, role: str) -> bool:
    """A technician looks after employees. Accounts with more power belong to the manager."""
    return actor.role == Role.MANAGER or (actor.role == Role.TECHNICIAN and role == Role.EMPLOYEE)


def require_manage(actor: User, role: str) -> None:
    if not _may_manage(actor, role):
        raise DomainError("manager_only", "Only a manager may do this for this role.", status=403)


@transaction.atomic
def create_person(
    actor: User,
    *,
    email: str,
    full_name: str,
    site: Site,
    role: str = Role.EMPLOYEE,
    job_title: str = "",
    department: str = "",
    language: str = "en",
    invite_now: bool = True,
) -> User:
    actor, _ = lock_actor(actor)
    require_manage(actor, role)
    try:
        with transaction.atomic():
            person = User.objects.create_user(
                email,
                full_name=full_name.strip(),
                site=site,
                role=role,
                job_title=job_title,
                department=department,
                language=language,
            )
    except IntegrityError as error:
        raise ValidationError(
            {"email": ["Somebody already has this address."]}, code="unique"
        ) from error
    _log(AccessEventKind.CREATED, person, actor, role=role)
    if invite_now:
        _invite(actor, person)
    return person


@transaction.atomic
def update_person(actor: User, person_id: int, changes: dict[str, Any]) -> User:
    actor, people = lock_actor(actor, person_id)
    person = people[person_id]
    require_manage(actor, person.role)
    changes = dict(changes)
    old_email = person.email
    if "email" in changes:
        changes["email"] = changes["email"].strip().lower()
        if changes["email"] == old_email:
            del changes["email"]  # Forms send every field, also the ones nobody touched.
    if "email" in changes:
        if actor.role != Role.MANAGER:
            # The address receives the link that sets a password. Whoever can change it can become
            # that person, so a technician may not.
            raise DomainError("manager_only", "Only a manager may change an address.", status=403)
        # Written before the change, so it goes to the old address.
        messages.write("address_changed", person, "/", actor=actor.full_name, new=changes["email"])
    for name, value in changes.items():
        setattr(person, name, value)
    try:
        with transaction.atomic():
            person.save(update_fields=list(changes))
    except IntegrityError as error:
        raise ValidationError(
            {"email": ["Somebody already has this address."]}, code="unique"
        ) from error
    if "email" in changes:
        # A link that went to the old address must not work any more.
        Invitation.objects.filter(user=person, accepted_at=None, revoked_at=None).update(
            revoked_at=timezone.now()
        )
        _log(AccessEventKind.EMAIL_CHANGED, person, actor, before=old_email, after=changes["email"])
    return person


def _invite(actor: User, person: User) -> None:
    now = timezone.now()
    Invitation.objects.filter(user=person, accepted_at=None, revoked_at=None).update(revoked_at=now)
    secret = new_secret("join")
    Invitation.objects.create(
        user=person,
        issued_by=actor,
        token_hash=digest(secret),
        created_at=now,
        expires_at=now + settings.INVITATION_LIFETIME,
    )
    _log(AccessEventKind.INVITED, person, actor)
    # The secret sits after "#", so it never reaches a server log or a Referer header.
    messages.write("invitation", person, f"/join#{secret}", days=settings.INVITATION_LIFETIME.days)


@transaction.atomic
def invite(actor: User, person_id: int) -> None:
    actor, people = lock_actor(actor, person_id)
    person = people[person_id]
    require_manage(actor, person.role)
    if not person.is_active:
        raise DomainError("person_inactive", "This person's access has ended.")
    _invite(actor, person)


def _open_invitation(secret: str) -> Invitation | None:
    return (
        Invitation.objects.select_related("user", "issued_by")
        .filter(
            token_hash=digest(secret),
            accepted_at=None,
            revoked_at=None,
            expires_at__gt=timezone.now(),
        )
        .first()
    )


def _invitation_or_error(secret: str) -> Invitation:
    invitation = _open_invitation(secret)
    if (
        invitation is None
        or not invitation.user.is_active
        # The one who sent the link must still be allowed to send it.
        or invitation.issued_by is None
        or not invitation.issued_by.is_active
        or not _may_manage(invitation.issued_by, invitation.user.role)
    ):
        raise DomainError("invitation_invalid", "This link does not work any more.", status=400)
    return invitation


def inspect_invitation(secret: str) -> User:
    return _invitation_or_error(secret).user


def check_password_rules(password: str, person: User) -> None:
    try:
        validate_password(password, person)
    except DjangoValidationError as error:
        raise ValidationError(
            {
                "password": [
                    ErrorDetail(item.message % (item.params or {}), item.code or "invalid")
                    for item in error.error_list
                ]
            }
        ) from error


@transaction.atomic
def accept_invitation(secret: str, password: str) -> User:
    found = _invitation_or_error(secret)
    # Lock both people, then read the invitation again: it may have been revoked meanwhile.
    people = lock_people([found.user_id, found.issued_by_id or found.user_id])
    invitation = _invitation_or_error(secret)
    person = people[invitation.user_id]
    check_password_rules(password, person)
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_at"])
    person.set_password(password)
    person.access_version += 1
    person.save(update_fields=["password", "access_version"])
    # A new link is also the answer to "somebody else knows my password". Whatever that somebody
    # made with the account must end too.
    withdrawn = _withdraw(person)
    _log(AccessEventKind.ACCEPTED, person, invitation.issued_by, **withdrawn)
    return person


@transaction.atomic
def change_password(actor: User, old: str, new: str) -> User:
    person, _ = lock_actor(actor)
    if not person.check_password(old):
        raise ValidationError({"old_password": ["The password is wrong."]}, code="wrong_password")
    check_password_rules(new, person)
    person.set_password(new)
    person.access_version += 1
    person.save(update_fields=["password", "access_version"])
    # People also change a password because somebody else knows it, so that person must not keep
    # an API key or an invitation.
    withdrawn = _withdraw(person)
    # A link that was sent to this person earlier would set another password without this one.
    Invitation.objects.filter(user=person, accepted_at=None, revoked_at=None).update(
        revoked_at=timezone.now()
    )
    _log(AccessEventKind.PASSWORD_CHANGED, person, person, **withdrawn)
    return person


@transaction.atomic
def create_token(actor: User, *, name: str, can_write: bool, days: int) -> tuple[ApiToken, str]:
    person, _ = lock_actor(actor)
    if can_write and person.role == Role.AUDITOR:
        raise DomainError("auditor_reads_only", "An auditor account only reads.", status=403)
    now = timezone.now()
    if person.tokens.filter(revoked_at=None, expires_at__gt=now).count() >= TOKENS_PER_PERSON:
        raise DomainError("too_many_tokens", "Revoke a token you do not use first.")
    secret = new_secret("kit")
    token = ApiToken.objects.create(
        user=person,
        name=name.strip(),
        hint=secret[:8],
        token_hash=digest(secret),
        can_write=can_write,
        expires_at=now + timedelta(days=days),
    )
    _log(AccessEventKind.TOKEN_CREATED, person, person, name=token.name, can_write=can_write)
    return token, secret


@transaction.atomic
def revoke_token(actor: User, token: ApiToken) -> None:
    person, _ = lock_actor(actor)
    changed = ApiToken.objects.filter(pk=token.pk, user=person, revoked_at=None).update(
        revoked_at=timezone.now()
    )
    if changed:
        _log(AccessEventKind.TOKEN_REVOKED, person, person, name=token.name)


@dataclass(frozen=True)
class Grants:
    """What a person has given out and still works."""

    tokens: int
    open_invitations: int
    # People who came in through this person's invitations. Most of them are colleagues with a
    # good reason to be here, so they are listed for a human to review and not cut off.
    accepted: list[User]


def grants_of(person: User) -> Grants:
    now = timezone.now()
    return Grants(
        tokens=person.tokens.filter(revoked_at=None, expires_at__gt=now).count(),
        open_invitations=person.invitations_issued.filter(
            accepted_at=None, revoked_at=None, expires_at__gt=now
        ).count(),
        accepted=list(
            User.objects.filter(
                is_active=True,
                invitations__issued_by=person,
                invitations__accepted_at__isnull=False,
            )
            .exclude(pk=person.pk)
            .distinct()
            .order_by("full_name", "id")
        ),
    )


def with_managers(person_id: int) -> list[int]:
    """All managers are locked together with the person, in one ordered query.

    Two managers who remove each other at the same moment then wait for one another, and the
    second one sees that nobody would be left.
    """
    managers = User.objects.filter(role=Role.MANAGER, is_active=True).values_list("pk", flat=True)
    return [person_id, *managers]


def keep_a_manager(losing: User, people: dict[int, User]) -> None:
    others = [
        one
        for one in people.values()
        if one.pk != losing.pk and one.role == Role.MANAGER and one.is_active
    ]
    if losing.role == Role.MANAGER and not others:
        raise DomainError("last_manager", "There must be at least one manager.")


def _withdraw(person: User) -> dict[str, int]:
    """Takes back every invitation and every API key the person has given out."""
    now = timezone.now()
    return {
        "invitations": Invitation.objects.filter(
            issued_by=person, accepted_at=None, revoked_at=None
        ).update(revoked_at=now),
        "tokens": person.tokens.filter(revoked_at=None).update(revoked_at=now),
    }


def _release_tickets(person: User, actor: User | None) -> int:
    # Tickets build on people, so this one step back is imported only when it is needed.
    from kitroom.tickets.services import release_tickets  # noqa: PLC0415

    return release_tickets(person, actor)


def end_access(person: User, actor: User | None, *, reason: str) -> None:
    """Ends access of a person whose row the caller has locked, with all they have given out."""
    if not person.is_active:
        return
    person.is_active = False
    person.access_version += 1
    person.save(update_fields=["is_active", "access_version"])
    withdrawn = _withdraw(person)
    withdrawn["tickets"] = _release_tickets(person, actor)
    Invitation.objects.filter(user=person, accepted_at=None, revoked_at=None).update(
        revoked_at=timezone.now()
    )
    _log(AccessEventKind.REVOKED, person, actor, reason=reason, **withdrawn)


@transaction.atomic
def revoke_access(actor: User, person_id: int, reason: str) -> User:
    actor, people = lock_actor(actor, *with_managers(person_id))
    person = people[person_id]
    if person.pk == actor.pk:
        raise DomainError("not_yourself", "Ask another manager to do this for you.")
    keep_a_manager(person, people)
    end_access(person, actor, reason=reason)
    return person


@transaction.atomic
def restore_access(actor: User, person_id: int) -> User:
    actor, people = lock_actor(actor, person_id)
    person = people[person_id]
    if person.is_active:
        return person
    if person.offboardings.filter(status="open").exists():
        # The daily job would end the access again a few minutes later.
        raise DomainError("still_leaving", "Cancel the leaving of this person first.")
    # The old password is gone: access starts again with a new invitation.
    person.is_active = True
    person.set_unusable_password()
    person.access_version += 1
    person.save(update_fields=["is_active", "password", "access_version"])
    _log(AccessEventKind.RESTORED, person, actor)
    _invite(actor, person)
    return person


@transaction.atomic
def change_role(actor: User, person_id: int, role: str) -> User:
    actor, people = lock_actor(actor, *with_managers(person_id))
    person = people[person_id]
    if person.pk == actor.pk:
        raise DomainError("not_yourself", "Ask another manager to do this for you.")
    if person.role == role:
        return person
    if role == Role.AUDITOR and person.assignments.filter(closed_at=None).exists():
        raise DomainError(
            "auditor_holds_equipment",
            "An auditor cannot confirm a return. Collect the equipment first.",
        )
    keep_a_manager(person, people)
    before, person.role = person.role, role
    person.save(update_fields=["role"])
    # Invitations and writing tokens were given out with the old powers.
    withdrawn = _withdraw(person)
    if not person.is_it:
        withdrawn["tickets"] = _release_tickets(person, actor)
    _log(AccessEventKind.ROLE_CHANGED, person, actor, before=before, after=role, **withdrawn)
    return person
