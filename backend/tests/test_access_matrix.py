"""Calls every address of the API with every role.

`MATRIX` says who may call what. An address that is missing here fails the test, so nobody can add
one and forget to decide who may use it. An address without a rule in the view is closed for
everybody and fails too, because its row here will not match.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.urls import URLPattern, URLResolver, get_resolver

from kitroom.equipment import services as equipment
from kitroom.equipment.models import Assignment
from kitroom.leaving import services as leaving
from kitroom.people import services as people
from kitroom.people.models import User
from kitroom.stocktakes import services as stocktakes
from kitroom.tickets import services as tickets
from tests.conftest import PASSWORD, World, build_world, client_for

# E employee, T technician, M manager, A auditor, "-" somebody who is not signed in
EVERYBODY = "ETMA-"
SIGNED_IN = "ETMA"
WORKERS = "ETM"
IT = "TM"
IT_AND_AUDIT = "TMA"

SECRET = "CANARY"  # is in everything an employee must never read


def png() -> SimpleUploadedFile:
    from io import BytesIO

    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (4, 4), "teal").save(buffer, "PNG")
    return SimpleUploadedFile("photo.png", buffer.getvalue(), "image/png")


@dataclass
class Stage:
    """The world plus one object of every kind. `own` belongs to Olena, `foreign` to Taras."""

    world: World
    own: dict[str, Any]
    foreign: dict[str, Any]
    current: dict[str, Any] = field(default_factory=dict)  # the set used by the present call


def set_stage() -> Stage:
    world = build_world()
    world.taras.full_name = f"Taras {SECRET}"
    world.taras.save()

    def things(person: User, title: str) -> dict[str, Any]:
        paper = world.give(person)
        waiting = world.offer(person)
        ticket = world.ticket(person, title=title, asset=paper.asset)
        tickets.attach_to_ticket(person, ticket.pk, [png()])
        note = tickets.comment(
            world.technician,
            ticket.pk,
            body=f"{SECRET} internal",
            internal=True,
            uploads=[png()],
        )
        hidden = note.attachments.get()
        hidden_name = type(hidden).objects.filter(pk=hidden.pk)
        hidden_name.update(name=f"{SECRET}.png")
        token, _ = people.create_token(person, name=title, can_write=False, days=1)
        return {
            "paper": paper.pk,
            "waiting": waiting.pk,
            "asset": paper.asset_id,
            "tag": paper.asset.tag,
            "ticket": ticket.pk,
            "attachment": ticket.attachments.get(comment=None).pk,
            "hidden": hidden.pk,
            "token": token.pk,
            "person": person.pk,
        }

    own = things(world.olena, "My screen")
    foreign = things(world.taras, f"{SECRET} title")
    for paper in (own["paper"], foreign["paper"]):
        asset_id = Assignment.objects.get(pk=paper).asset_id
        equipment.describe(world.technician, asset_id, {"notes": f"{SECRET} notes of IT"})
    leaver = world.person(f"Leaver {SECRET}")
    shared = {
        "stocktake": stocktakes.start(world.technician, {"site": world.site, "note": SECRET}).pk,
        "offboarding": leaving.start(
            world.technician, person_id=leaver.pk, last_day=date(2030, 1, 1)
        ).pk,
        "spare": world.asset().pk,
        "site": world.site.pk,
    }
    return Stage(world, {**own, **shared}, {**foreign, **shared})


@dataclass(frozen=True)
class Row:
    roles: str
    body: Callable[[Stage], dict[str, Any]] | None = None
    key: str = ""  # which object the {pk} in the address means
    upload: bool = False
    # Objects of other people do not exist for: "E" employees, "ALL" for everybody.
    foreign_hidden_from: str = ""


def reason(_: Stage) -> dict[str, Any]:
    return {"reason": "Because"}


def note(_: Stage) -> dict[str, Any]:
    return {"note": "Because"}


KIT = "/api/my/kit/{pk}/"
ASSET = "/api/assets/{pk}/"
PAPER = "/api/assignments/{pk}/"
TICKET = "/api/tickets/{pk}/"
PERSON = "/api/people/{pk}/"
COUNT = "/api/stocktakes/{pk}/"
LEAVING = "/api/offboardings/{pk}/"

MATRIX: dict[tuple[str, str], Row] = {
    # Session. A wrong password and a wrong link are 400, which means "you may ask".
    ("GET", "/api/session/"): Row(EVERYBODY),
    ("PATCH", "/api/session/"): Row(SIGNED_IN, lambda s: {"language": "uk"}),
    ("POST", "/api/session/login/"): Row(
        EVERYBODY, lambda s: {"email": s.world.olena.email, "password": PASSWORD}
    ),
    ("POST", "/api/session/logout/"): Row(SIGNED_IN),
    ("POST", "/api/session/password/"): Row(
        SIGNED_IN, lambda s: {"old_password": PASSWORD, "password": "another-long-password"}
    ),
    ("POST", "/api/invitations/inspect/"): Row(EVERYBODY, lambda s: {"secret": "x"}),
    ("POST", "/api/invitations/accept/"): Row(
        EVERYBODY, lambda s: {"secret": "x", "password": "y"}
    ),
    ("GET", "/api/tokens/"): Row(SIGNED_IN),
    ("POST", "/api/tokens/"): Row(SIGNED_IN, lambda s: {"name": "script"}),
    ("DELETE", "/api/tokens/{pk}/"): Row("E", key="token", foreign_hidden_from="ALL"),
    # People
    ("GET", "/api/people/"): Row(IT_AND_AUDIT),
    ("POST", "/api/people/"): Row(
        IT, lambda s: {"email": "new@example.com", "full_name": "New", "site": s.own["site"]}
    ),
    ("GET", PERSON): Row(IT_AND_AUDIT, key="person"),
    ("PATCH", PERSON): Row(IT, lambda s: {"job_title": "Lead"}, "person"),
    ("POST", PERSON + "invite/"): Row(IT, key="person"),
    ("POST", PERSON + "role/"): Row("M", lambda s: {"role": "technician"}, "person"),
    ("GET", PERSON + "access/"): Row("MA", key="person"),
    ("POST", PERSON + "revoke-access/"): Row("M", reason, "person"),
    ("POST", PERSON + "restore-access/"): Row("M", key="person"),
    ("GET", "/api/sites/"): Row(SIGNED_IN),
    ("POST", "/api/sites/"): Row("M", lambda s: {"name": "Lviv", "timezone": "Europe/Kyiv"}),
    ("GET", "/api/sites/{pk}/calendar/"): Row(IT_AND_AUDIT, key="site"),
    ("PUT", "/api/sites/{pk}/calendar/"): Row(
        "M",
        lambda s: {
            "timezone": "Europe/Kyiv",
            "hours": [{"weekday": 0, "opens": "09:00", "closes": "18:00"}],
            "holidays": [],
        },
        "site",
    ),
    # Equipment
    ("GET", "/api/categories/"): Row(SIGNED_IN),
    ("POST", "/api/categories/"): Row(IT, lambda s: {"name": "Dock"}),
    ("GET", "/api/models/"): Row(IT_AND_AUDIT),
    ("POST", "/api/models/"): Row(
        IT,
        lambda s: {
            "category": s.world.model.category_id,
            "manufacturer": "Apple",
            "name": "MacBook",
        },
    ),
    ("GET", "/api/locations/"): Row(IT_AND_AUDIT),
    ("POST", "/api/locations/"): Row(IT, lambda s: {"site": s.own["site"], "name": "Hall"}),
    ("GET", "/api/assets/"): Row(IT_AND_AUDIT),
    ("POST", "/api/assets/"): Row(
        IT,
        lambda s: {"tag": "NEW", "model": s.world.model.pk, "location": s.world.shelf.pk},
    ),
    ("GET", ASSET): Row(IT_AND_AUDIT, key="asset"),
    ("PATCH", ASSET): Row(IT, lambda s: {"notes": "x"}, "asset"),
    ("GET", "/api/assets/by-tag/{tag}/"): Row(IT_AND_AUDIT, key="tag"),
    ("GET", ASSET + "history/"): Row(IT_AND_AUDIT, key="asset"),
    ("GET", ASSET + "verify/"): Row(IT_AND_AUDIT, key="asset"),
    ("GET", "/api/assets/labels/"): Row(IT_AND_AUDIT),
    ("GET", "/api/assets/export.csv/"): Row(IT_AND_AUDIT),
    ("POST", ASSET + "relocate/"): Row(IT, lambda s: {"location": s.world.desk.pk}, "spare"),
    ("POST", ASSET + "start-repair/"): Row(IT, note, "spare"),
    ("POST", ASSET + "finish-repair/"): Row(IT, note, "spare"),
    ("POST", ASSET + "found/"): Row(IT, note, "spare"),
    ("POST", ASSET + "lost/"): Row("M", note, "spare"),
    ("POST", ASSET + "retire/"): Row("M", note, "spare"),
    ("POST", "/api/imports/"): Row(
        IT, lambda s: {"file": SimpleUploadedFile("a.csv", b"x")}, upload=True
    ),
    ("GET", "/api/imports/{pk}/"): Row("", key="spare", foreign_hidden_from="ALL"),
    ("POST", "/api/imports/{pk}/apply/"): Row("", key="spare", foreign_hidden_from="ALL"),
    ("GET", "/api/imports/template.csv/"): Row(IT),
    # Hand-overs
    ("GET", "/api/assignments/"): Row(IT_AND_AUDIT),
    ("POST", "/api/assignments/"): Row(
        IT, lambda s: {"holder": s.world.olena.pk, "assets": [s.own["spare"]]}
    ),
    ("GET", PAPER): Row(IT_AND_AUDIT, key="paper"),
    ("POST", PAPER + "cancel/"): Row(IT, reason, "waiting"),
    ("POST", PAPER + "receive/"): Row(
        IT, lambda s: {"condition": "good", "location": s.world.shelf.pk}, "paper"
    ),
    ("POST", PAPER + "close-unsigned/"): Row("M", reason, "paper"),
    ("GET", "/api/my/kit/"): Row(SIGNED_IN),
    ("GET", KIT): Row("E", key="paper", foreign_hidden_from="ALL"),
    ("POST", "/api/my/kit/confirm/"): Row(
        "E", lambda s: {"ids": [s.current["waiting"]]}, foreign_hidden_from="ALL"
    ),
    ("POST", KIT + "decline/"): Row("E", reason, "waiting", foreign_hidden_from="ALL"),
    ("POST", KIT + "start-return/"): Row("E", key="paper", foreign_hidden_from="ALL"),
    ("POST", KIT + "stop-return/"): Row("E", reason, "paper", foreign_hidden_from="ALL"),
    ("POST", KIT + "confirm-return/"): Row("E", key="paper", foreign_hidden_from="ALL"),
    # Tickets
    ("GET", "/api/tickets/"): Row(SIGNED_IN),
    ("POST", "/api/tickets/"): Row(
        WORKERS, lambda s: {"kind": "request", "title": "Mouse", "description": "Please"}
    ),
    ("GET", TICKET): Row(SIGNED_IN, key="ticket", foreign_hidden_from="E"),
    ("POST", TICKET + "move/"): Row(
        WORKERS, lambda s: {"status": "cancelled", "note": "x"}, "ticket", foreign_hidden_from="E"
    ),
    ("POST", TICKET + "comments/"): Row(
        WORKERS, lambda s: {"body": "Hello"}, "ticket", upload=True, foreign_hidden_from="E"
    ),
    ("POST", TICKET + "files/"): Row(
        WORKERS, lambda s: {"files": [png()]}, "ticket", upload=True, foreign_hidden_from="E"
    ),
    ("POST", TICKET + "assign/"): Row(IT, lambda s: {"assignee": s.world.technician.pk}, "ticket"),
    ("POST", TICKET + "priority/"): Row(IT, lambda s: {"priority": "high"}, "ticket"),
    ("GET", "/api/tickets/assignees/"): Row(IT_AND_AUDIT),
    ("GET", "/api/attachments/{pk}/"): Row(SIGNED_IN, key="attachment", foreign_hidden_from="E"),
    ("GET", "/api/sla/"): Row(SIGNED_IN),
    ("PUT", "/api/sla/{pk}/"): Row(
        "M", lambda s: {"response_minutes": 10, "resolve_minutes": 20}, "priority"
    ),
    # Leaving
    ("GET", "/api/offboardings/"): Row(IT_AND_AUDIT),
    ("POST", "/api/offboardings/"): Row(
        IT, lambda s: {"person": s.world.olena.pk, "last_day": "2030-01-01"}
    ),
    ("GET", LEAVING): Row(IT_AND_AUDIT, key="offboarding"),
    ("POST", LEAVING + "complete/"): Row("M", key="offboarding"),
    ("POST", LEAVING + "cancel/"): Row("M", key="offboarding"),
    # Stocktakes
    ("GET", "/api/stocktakes/"): Row(IT_AND_AUDIT),
    ("POST", "/api/stocktakes/"): Row(IT, lambda s: {"site": s.own["site"]}),
    ("GET", COUNT): Row(IT_AND_AUDIT, key="stocktake"),
    ("GET", COUNT + "items/"): Row(IT_AND_AUDIT, key="stocktake"),
    ("POST", COUNT + "scan/"): Row(IT, lambda s: {"code": "KR-0001"}, "stocktake"),
    ("POST", COUNT + "close/"): Row(IT, key="stocktake"),
    ("POST", COUNT + "cancel/"): Row(IT, key="stocktake"),
    ("GET", COUNT + "act.csv/"): Row(IT_AND_AUDIT, key="stocktake"),
    # Reports
    ("GET", "/api/reports/desk/"): Row(IT_AND_AUDIT),
    ("GET", "/api/reports/reliability/"): Row(IT_AND_AUDIT),
    ("GET", "/api/reports/ledger/"): Row(IT_AND_AUDIT),
}


def _clean(pattern: str) -> str:
    import re

    path = re.sub(r"\(\?P<(\w+)>[^()]*(?:\([^()]*\)[^()]*)*\)", r"{\1}", pattern)
    return path.replace("^", "").replace("$", "").replace("\\", "")


def operations() -> Iterator[tuple[str, str]]:
    """Reads the addresses from Django itself, so none can hide from the test."""

    def walk(patterns: list[Any], prefix: str) -> Iterator[tuple[str, str]]:
        for entry in patterns:
            path = prefix + _clean(str(entry.pattern))
            if isinstance(entry, URLResolver):
                yield from walk(entry.url_patterns, path)
            elif isinstance(entry, URLPattern) and path.startswith("/api/"):
                view = getattr(entry.callback, "cls", None)
                assert view is not None, f"{path} is not a DRF view: nothing checks its access"
                actions = getattr(entry.callback, "actions", None)
                names = actions or [name for name in view.http_method_names if hasattr(view, name)]
                for method in names:
                    if method in view.http_method_names and method not in {"options", "head"}:
                        yield method.upper(), path

    yield from walk(get_resolver().url_patterns, "/")


def call(
    stage: Stage,
    objects: dict[str, Any],
    user: User | None,
    key: tuple[str, str],
    token: str = "",
) -> Any:
    method, address = key
    row = MATRIX[key]
    stage.current = objects
    value = "low" if row.key == "priority" else objects.get(row.key, "")
    path = address.replace("{pk}", str(value)).replace("{tag}", str(value))
    if address.endswith("labels/"):
        path += f"?ids={objects['asset']}"
    body = row.body(stage) if row.body else {}
    client = client_for(user)
    if token:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    send = getattr(client, method.lower())
    if method == "GET":
        return send(path)
    return send(path, body, format="multipart" if row.upload else "json")


@pytest.fixture
def stage(db: None) -> Stage:
    return set_stage()


def roles(world: World) -> dict[str, User | None]:
    return {
        "E": world.olena,
        "T": world.technician,
        "M": world.manager,
        "A": world.auditor,
        "-": None,
    }


def test_every_address_is_in_the_matrix() -> None:
    real = set(operations())
    assert real - set(MATRIX) == set(), "Decide who may call these and add them to MATRIX"
    assert set(MATRIX) - real == set(), "These addresses do not exist any more"


@pytest.mark.parametrize("key", list(MATRIX), ids=" ".join)
def test_who_may_call(stage: Stage, key: tuple[str, str]) -> None:
    row = MATRIX[key]
    for letter, user in roles(stage.world).items():
        with transaction.atomic():
            status = call(stage, stage.own, user, key).status_code
            transaction.set_rollback(True)
        if letter in row.roles:
            # 400 and 409 mean that the request went past the access check.
            assert status in {200, 201, 204, 400, 409}, f"{letter} must be let in, got {status}"
        elif letter == "-":
            assert status == 401
        elif row.foreign_hidden_from == "ALL":
            assert status in {403, 404}
        else:
            assert status == 403, f"{letter} must be refused, got {status}"


@pytest.mark.parametrize(
    "key", [key for key, row in MATRIX.items() if row.foreign_hidden_from], ids=" ".join
)
def test_foreign_objects_do_not_exist(stage: Stage, key: tuple[str, str]) -> None:
    hidden_from = MATRIX[key].foreign_hidden_from
    for letter, user in roles(stage.world).items():
        if user is None or (hidden_from != "ALL" and letter not in hidden_from):
            continue
        with transaction.atomic():
            status = call(stage, stage.foreign, user, key).status_code
            transaction.set_rollback(True)
        assert status in {403, 404}, f"{letter} reached a foreign object: {status}"
        if letter in MATRIX[key].roles:
            assert status == 404  # not 403: the answer must not tell that the object exists


@pytest.mark.parametrize("key", [key for key in MATRIX if key[0] == "GET"], ids=" ".join)
def test_an_employee_never_reads_a_secret(stage: Stage, key: tuple[str, str]) -> None:
    for objects in (stage.own, stage.foreign):
        response = call(stage, objects, stage.world.olena, key)
        body = b"".join(response.streaming_content) if response.streaming else response.content
        assert SECRET.encode() not in body


def test_the_secrets_are_really_there(stage: Stage) -> None:
    """Without this, the test above would also pass if the data were simply empty."""
    technician = stage.world.technician
    seen = [
        key[1]
        for key in MATRIX
        if key[0] == "GET"
        and key[1] not in {"/api/attachments/{pk}/", "/api/assets/export.csv/"}
        and SECRET.encode() in call(stage, stage.foreign, technician, key).content
    ]
    assert {TICKET, "/api/tickets/", ASSET, "/api/people/", PAPER, COUNT, LEAVING} <= set(seen)


def test_an_auditor_changes_nothing(stage: Stage) -> None:
    own_account = {"/api/session/", "/api/session/login/", "/api/session/logout/"}
    own_account |= {"/api/session/password/", "/api/tokens/"}
    own_account |= {"/api/invitations/inspect/", "/api/invitations/accept/"}
    for (method, address), row in MATRIX.items():
        if method != "GET" and address not in own_account:
            assert "A" not in row.roles, f"{method} {address}"


# What gives or takes access, and everything about one's own account: a person in a browser only.
NOT_WITH_A_TOKEN = {
    ("PATCH", "/api/session/"),
    ("POST", "/api/session/logout/"),
    ("POST", "/api/session/password/"),
    ("GET", "/api/tokens/"),
    ("POST", "/api/tokens/"),
    ("DELETE", "/api/tokens/{pk}/"),
    ("POST", "/api/people/"),
    ("PATCH", PERSON),
    ("POST", PERSON + "invite/"),
    ("POST", PERSON + "role/"),
    ("POST", PERSON + "revoke-access/"),
    ("POST", PERSON + "restore-access/"),
    ("POST", "/api/offboardings/"),
    ("POST", LEAVING + "complete/"),
    ("POST", LEAVING + "cancel/"),
}


OUTSIDE = {"healthz", "(?!api/|static/).*"}  # the health check and the page of the interface


@pytest.mark.parametrize(
    "key",
    [key for key, row in MATRIX.items() if "M" in row.roles or key in NOT_WITH_A_TOKEN],
    ids=" ".join,
)
def test_what_a_token_may_do(stage: Stage, key: tuple[str, str]) -> None:
    """The strongest token there is: of a manager, allowed to write."""
    _, secret = people.create_token(stage.world.manager, name="all", can_write=True, days=1)
    status = call(stage, stage.own, None, key, token=secret).status_code
    if key in NOT_WITH_A_TOKEN:
        assert status == 403
    else:
        assert status in {200, 201, 204, 400, 409}


def test_addresses_outside_the_api_are_known() -> None:
    """They have no access rule, so a new one needs a look by a human."""
    outside = {
        _clean(str(entry.pattern))
        for entry in get_resolver().url_patterns
        if not _clean(str(entry.pattern)).startswith("api/")
    }
    assert outside == OUTSIDE


def test_a_view_without_a_rule_is_closed(world: World) -> None:
    from rest_framework.request import Request
    from rest_framework.test import APIRequestFactory
    from rest_framework.views import APIView

    from kitroom.core.access import Access

    class Forgotten(APIView):
        pass

    request = Request(APIRequestFactory().get("/"))
    request.user = world.manager
    assert Access().has_permission(request, Forgotten()) is False
