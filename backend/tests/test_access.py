"""Accounts: invitations, tokens, sessions, and what happens when access ends."""

import re
from datetime import timedelta

import pytest
from django.conf import settings
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from kitroom.core.errors import DomainError
from kitroom.core.models import OutboxEmail
from kitroom.people import services
from kitroom.people.models import ApiToken, Invitation, User
from kitroom.tickets import services as tickets
from tests.conftest import PASSWORD, World, client_for

NEW_PASSWORD = "a-brand-new-password"


def link_for(person: User) -> str:
    body = OutboxEmail.objects.filter(recipient=person.email).latest("id").body
    found = re.search(r"/join#(\S+)", body)
    assert found
    return found.group(1)


def bearer(secret: str) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {secret}")
    return client


def test_a_new_person_comes_in(world: World) -> None:
    created = client_for(world.technician).post(
        "/api/people/",
        {"email": "Nina@Example.com", "full_name": "Nina", "site": world.site.pk},
    )
    assert created.status_code == 201
    assert created.json()["email"] == "nina@example.com"
    assert created.json()["can_sign_in"] is False
    # The link goes to the person only, never to the one who invites.
    assert "join" not in str(created.json())

    nina = User.objects.get(email="nina@example.com")
    secret = link_for(nina)
    assert Invitation.objects.get().token_hash != secret
    browser = APIClient()
    weak = browser.post("/api/invitations/accept/", {"secret": secret, "password": "short"})
    assert weak.json()["fields"]["password"][0]["code"] == "password_too_short"
    entered = browser.post("/api/invitations/accept/", {"secret": secret, "password": NEW_PASSWORD})
    assert entered.json()["person"]["full_name"] == "Nina"
    assert browser.get("/api/my/kit/").status_code == 200
    again = APIClient().post(
        "/api/invitations/accept/", {"secret": secret, "password": NEW_PASSWORD}
    )
    assert again.json()["code"] == "invitation_invalid"


def test_an_old_link_stops_working(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    services.invite(world.technician, world.olena.pk)
    first = link_for(world.olena)
    services.invite(world.technician, world.olena.pk)
    second = link_for(world.olena)
    with pytest.raises(DomainError):
        services.inspect_invitation(first)
    services.inspect_invitation(second)
    time_machine.move_to(timezone.now() + settings.INVITATION_LIFETIME)
    with pytest.raises(DomainError):
        services.inspect_invitation(second)


def test_ending_access_ends_everything_the_person_gave_out(world: World) -> None:
    gone = world.technician
    browser = APIClient()
    signed_in = browser.post("/api/session/login/", {"email": gone.email, "password": PASSWORD})
    assert signed_in.status_code == 200
    _, secret = services.create_token(gone, name="script", can_write=True, days=30)
    assert bearer(secret).get("/api/assets/").status_code == 200
    services.invite(gone, world.olena.pk)
    link = link_for(world.olena)
    accomplice = services.create_person(
        gone, email="friend@example.com", full_name="Friend", site=world.site
    )
    services.accept_invitation(link_for(accomplice), NEW_PASSWORD)

    before = client_for(world.manager).get(f"/api/people/{gone.pk}/access/").json()["grants"]
    assert (before["tokens"], before["open_invitations"]) == (1, 1)
    # Accounts that already work are shown to the manager instead of being cut off silently.
    assert [one["full_name"] for one in before["accepted"]] == ["Friend"]

    answer = client_for(world.manager).post(
        f"/api/people/{gone.pk}/revoke-access/", {"reason": "Dismissed"}
    )
    assert answer.json()["is_active"] is False
    assert browser.get("/api/assets/").status_code == 401
    assert bearer(secret).get("/api/assets/").json()["code"] == "token_invalid"
    refused = APIClient().post(
        "/api/invitations/accept/", {"secret": link, "password": NEW_PASSWORD}
    )
    assert refused.json()["code"] == "invitation_invalid"
    login = APIClient().post("/api/session/login/", {"email": gone.email, "password": PASSWORD})
    assert login.json()["code"] == "login_failed"

    # Coming back does not bring old sessions, tokens or the old password back.
    services.restore_access(world.manager, gone.pk)
    assert browser.get("/api/assets/").status_code == 401
    assert bearer(secret).get("/api/assets/").status_code == 401
    login = APIClient().post("/api/session/login/", {"email": gone.email, "password": PASSWORD})
    assert login.status_code == 400


def test_a_lower_role_takes_powers_back_at_once(world: World) -> None:
    browser = client_for(world.technician)
    _, secret = services.create_token(world.technician, name="s", can_write=True, days=30)
    services.invite(world.technician, world.olena.pk)
    services.change_role(world.manager, world.technician.pk, "employee")
    assert browser.get("/api/assets/").status_code == 403
    assert bearer(secret).get("/api/my/kit/").status_code == 401
    with pytest.raises(DomainError):
        services.inspect_invitation(link_for(world.olena))


def test_a_technician_cannot_climb(world: World) -> None:
    client = client_for(world.technician)
    new = {"email": "x@example.com", "full_name": "X", "site": world.site.pk}
    for role in ("technician", "manager", "auditor"):
        assert client.post("/api/people/", {**new, "role": role}).json()["code"] == "manager_only"
    for person in (world.manager, world.auditor, world.second_technician):
        url = f"/api/people/{person.pk}/"
        assert client.post(f"{url}invite/").json()["code"] == "manager_only"
        assert client.patch(url, {"job_title": "x"}).json()["code"] == "manager_only"
    # Changing the address and asking for a new link would open the account of an employee.
    url = f"/api/people/{world.olena.pk}/"
    assert client.patch(url, {"email": "me@example.com"}).json()["code"] == "manager_only"
    assert client.patch(url, {"role": "manager", "is_active": False}).status_code == 200
    world.olena.refresh_from_db()
    assert (world.olena.role, world.olena.is_active) == ("employee", True)


def test_a_new_address_kills_the_link_sent_to_the_old_one(world: World) -> None:
    services.invite(world.manager, world.olena.pk)
    link = link_for(world.olena)
    services.update_person(world.manager, world.olena.pk, {"email": "olena.new@example.com"})
    with pytest.raises(DomainError):
        services.inspect_invitation(link)


def test_correcting_a_job_title_keeps_the_link(world: World) -> None:
    services.invite(world.technician, world.olena.pk)
    answer = client_for(world.technician).patch(
        f"/api/people/{world.olena.pk}/",
        {"email": f" {world.olena.email.upper()}", "job_title": "Lead"},
    )
    assert answer.status_code == 200
    assert services.inspect_invitation(link_for(world.olena)) == world.olena
    assert not world.olena.access_events.filter(kind="email_changed").exists()


def test_a_changed_address_is_written_down_and_told_to_the_old_one(world: World) -> None:
    old = world.second_manager.email
    services.update_person(world.manager, world.second_manager.pk, {"email": "other@example.com"})
    event = world.second_manager.access_events.get(kind="email_changed")
    assert (event.actor, event.data) == (
        world.manager,
        {"before": old, "after": "other@example.com"},
    )
    assert "other@example.com" in OutboxEmail.objects.get(recipient=old).body


def test_a_new_link_ends_what_a_thief_made(world: World) -> None:
    _, secret = services.create_token(world.technician, name="thief", can_write=True, days=300)
    services.invite(world.technician, world.olena.pk)
    services.invite(world.manager, world.technician.pk)
    services.accept_invitation(link_for(world.technician), NEW_PASSWORD)
    assert bearer(secret).get("/api/assets/").status_code == 401
    with pytest.raises(DomainError):
        services.inspect_invitation(link_for(world.olena))


@pytest.mark.parametrize("how", ["revoked", "employee", "auditor"])
def test_tickets_of_somebody_who_left_it_return_to_the_queue(world: World, how: str) -> None:
    ticket, done = world.ticket(world.olena), world.ticket(world.olena)
    for one in (ticket, done):
        tickets.move(world.technician, one.pk, "in_progress")
    tickets.move(world.technician, done.pk, "cancelled", "Twice")
    if how == "revoked":
        services.revoke_access(world.manager, world.technician.pk, "Left")
    else:
        services.change_role(world.manager, world.technician.pk, how)
    ticket.refresh_from_db()
    done.refresh_from_db()
    assert ticket.assignee is None
    assert done.assignee == world.technician  # a finished ticket keeps its history
    last = ticket.events.order_by("-id").first()
    assert last is not None
    assert (last.kind, last.actor, last.after) == ("assignee", world.manager, "")


def test_managers_do_not_lock_themselves_out(world: World) -> None:
    for action in ("revoke-access/", "role/"):
        answer = client_for(world.manager).post(
            f"/api/people/{world.manager.pk}/{action}", {"reason": "x", "role": "employee"}
        )
        assert answer.json()["code"] == "not_yourself"


def test_tokens_have_limits(world: World) -> None:
    _, reading = services.create_token(world.manager, name="r", can_write=False, days=1)
    _, writing = services.create_token(world.manager, name="w", can_write=True, days=1)
    asset = world.asset()
    url = f"/api/assets/{asset.pk}/"
    assert bearer(reading).get(url).status_code == 200
    assert bearer(reading).patch(url, {"notes": "x"}).status_code == 403
    assert bearer(writing).patch(url, {"notes": "x"}).status_code == 200
    # Nothing that gives or takes access is possible with a token.
    for method, path, body in [
        ("post", "/api/tokens/", {"name": "more"}),
        ("get", "/api/tokens/", None),
        ("post", "/api/people/", {}),
        ("post", f"/api/people/{world.olena.pk}/invite/", {}),
        ("post", f"/api/people/{world.olena.pk}/revoke-access/", {"reason": "x"}),
        ("post", "/api/session/password/", {}),
    ]:
        assert getattr(bearer(writing), method)(path, body).status_code == 403, path
    assert ApiToken.objects.filter(token_hash__in=[reading, writing]).count() == 0
    with pytest.raises(DomainError):
        services.create_token(world.auditor, name="w", can_write=True, days=1)


def test_a_token_expires(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    _, secret = services.create_token(world.manager, name="r", can_write=False, days=1)
    time_machine.move_to(timezone.now() + timedelta(days=1, seconds=1))
    assert bearer(secret).get("/api/assets/").status_code == 401


def test_a_new_password_signs_out_other_browsers(world: World) -> None:
    here, there = client_for(world.olena), client_for(world.olena)
    wrong = here.post("/api/session/password/", {"old_password": "nope", "password": NEW_PASSWORD})
    assert wrong.json()["fields"]["old_password"][0]["code"] == "wrong_password"
    here.post("/api/session/password/", {"old_password": PASSWORD, "password": NEW_PASSWORD})
    assert here.get("/api/my/kit/").status_code == 200
    assert there.get("/api/my/kit/").status_code == 401


def test_a_new_password_ends_what_was_given_out(world: World) -> None:
    """Somebody who knew the old password must not keep a key of their own."""
    stale = User.objects.get(pk=world.technician.pk)
    _, secret = services.create_token(world.technician, name="r", can_write=False, days=1)
    services.invite(world.technician, world.olena.pk)
    assert bearer(secret).get("/api/assets/").status_code == 200
    client_for(world.technician).post(
        "/api/session/password/", {"old_password": PASSWORD, "password": NEW_PASSWORD}
    )
    assert bearer(secret).get("/api/assets/").status_code == 401
    assert not world.olena.invitations.filter(accepted_at=None, revoked_at=None).exists()
    # A request of the old session that was already on its way when the password changed.
    with pytest.raises(DomainError) as error:
        services.create_token(stale, name="late", can_write=True, days=1)
    assert error.value.code == "access_changed"


def test_a_new_password_ends_an_older_link(world: World) -> None:
    """The link sets a password without the old one, so a forgotten letter must not work later."""
    services.invite(world.technician, world.olena.pk)
    link = world.olena.invitations.get(accepted_at=None, revoked_at=None)
    client_for(world.olena).post(
        "/api/session/password/", {"old_password": PASSWORD, "password": NEW_PASSWORD}
    )
    link.refresh_from_db()
    assert link.revoked_at is not None


def test_guessing_the_password_in_an_open_session_is_slowed_down(world: World) -> None:
    here, there = client_for(world.olena), client_for(world.olena)
    guess = {"old_password": "nope", "password": NEW_PASSWORD}
    for number in range(10):
        one = here if number % 2 else there
        assert one.post("/api/session/password/", guess).status_code == 400
    right = {"old_password": PASSWORD, "password": NEW_PASSWORD}
    assert here.post("/api/session/password/", right).status_code == 429
    assert client_for(world.taras).post("/api/session/password/", right).status_code == 200


def test_guessing_passwords_is_slowed_down(world: World) -> None:
    for _ in range(10):
        APIClient().post("/api/session/login/", {"email": world.olena.email, "password": "x"})
    answer = APIClient().post(
        "/api/session/login/", {"email": world.olena.email.upper(), "password": PASSWORD}
    )
    assert answer.status_code == 429
    assert answer.json()["meta"]["wait"] > 0
    other = APIClient().post(
        "/api/session/login/", {"email": world.taras.email, "password": PASSWORD}
    )
    assert other.status_code == 200


def test_invented_addresses_do_not_push_out_the_limits(world: World, settings) -> None:  # type: ignore[no-untyped-def]
    """With the real cache: it lives in the database and has a size."""
    from config import settings as real

    settings.CACHES = real.CACHES
    statuses = [
        APIClient()
        .post("/api/session/login/", {"email": f"nobody{n}@example.com", "password": "x"})
        .status_code
        for n in range(400)
    ]
    assert statuses.count(400) == 60  # the limit of one computer
    assert set(statuses[60:]) == {429}
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM core_cache")
        # A refused attempt writes nothing, so the table cannot be filled from one computer.
        assert cursor.fetchone()[0] == 61


def test_other_sites_cannot_send_requests(world: World) -> None:
    client = APIClient(enforce_csrf_checks=True)
    login = {"email": world.olena.email, "password": PASSWORD}
    assert client.post("/api/session/login/", login).status_code == 403
    client.get("/api/session/")
    token = client.cookies["csrftoken"].value
    signed_in = client.post("/api/session/login/", login, HTTP_X_CSRFTOKEN=token)
    assert signed_in.status_code == 200
    assert client.patch("/api/session/", {"language": "uk"}).status_code == 403


def test_an_auditor_must_not_hold_equipment(world: World) -> None:
    world.give(world.olena)
    with pytest.raises(DomainError) as error:
        services.change_role(world.manager, world.olena.pk, "auditor")
    assert error.value.code == "auditor_holds_equipment"


def test_pages_have_security_headers(client) -> None:  # type: ignore[no-untyped-def]
    page = client.get("/tickets/1")
    assert page.status_code == 200  # also when the interface is not built yet
    assert "default-src 'none'" in page["Content-Security-Policy"]
    assert "'unsafe-inline'" not in page["Content-Security-Policy"].split("style-src-attr")[0]
    assert page["X-Frame-Options"] == "DENY"
    assert client.get("/missing.js").status_code == 404


def test_only_the_named_proxy_says_who_the_visitor_is(settings) -> None:  # type: ignore[no-untyped-def]
    """Waitress removes the headers of everybody else, so a visitor cannot choose an address."""
    from waitress.proxy_headers import proxy_headers_middleware

    from kitroom.core.management.commands.serve import limits_and_proxies

    def seen_from(address: str) -> tuple[str, str | None, str]:
        found: dict[str, str] = {}
        options = limits_and_proxies()
        names = ("trusted_proxy", "trusted_proxy_count", "trusted_proxy_headers")
        proxy = {name: options[name] for name in names if name in options}
        application = proxy_headers_middleware(lambda environ, _: found.update(environ), **proxy)
        environ = {
            "REMOTE_ADDR": address,
            "HTTP_X_FORWARDED_FOR": "6.6.6.6, 203.0.113.7",
            "HTTP_X_FORWARDED_PROTO": "https",
            "wsgi.url_scheme": "http",
        }
        application(environ, None)
        return (
            found["REMOTE_ADDR"],
            found.get("HTTP_X_FORWARDED_FOR"),
            found["wsgi.url_scheme"],
        )

    assert seen_from("127.0.0.1") == ("127.0.0.1", None, "http")
    settings.PROXIES = 1
    settings.PROXY_ADDRESS = "127.0.0.1"
    assert seen_from("127.0.0.1") == ("203.0.113.7", "203.0.113.7", "https")
    assert seen_from("198.51.100.9") == ("198.51.100.9", None, "http")
