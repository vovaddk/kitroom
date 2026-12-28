from datetime import UTC, date, datetime

import pytest
from django.db import IntegrityError, transaction

from kitroom.core.errors import DomainError
from kitroom.equipment import services as equipment
from kitroom.leaving import services as leaving
from kitroom.stocktakes import services
from kitroom.stocktakes.models import Stocktake, StocktakeItem
from tests.conftest import World, client_for


def test_nobody_leaves_with_a_laptop(world: World) -> None:
    kept, back = world.give(world.olena), world.give(world.olena)
    offered = world.offer(world.olena)
    client = client_for(world.manager)
    started = client.post(
        "/api/offboardings/", {"person": world.olena.pk, "last_day": "2030-01-31"}
    ).json()
    url = f"/api/offboardings/{started['id']}/"
    assert started["missing"] == 3
    assert {one["id"] for one in started["items"]} == {kept.pk, back.pk, offered.pk}
    with pytest.raises(DomainError) as error:
        world.offer(world.olena)
    assert error.value.code == "person_leaving"

    equipment.cancel_offer(world.technician, offered.pk, "She leaves")
    equipment.start_return(world.olena, back.pk)
    equipment.receive(world.technician, back.pk, condition="good", location=world.shelf)
    refused = client.post(f"{url}complete/").json()
    assert (refused["code"], refused["meta"]["tags"]) == ("items_missing", [kept.asset.tag])

    equipment.mark_lost(world.manager, kept.asset_id, "She paid for it")
    done = client.post(f"{url}complete/").json()
    assert (done["status"], done["missing"]) == ("completed", 0)
    # The settled things stay on the paper.
    assert {one["status"] for one in done["items"]} == {"lost", "returned", "cancelled"}
    world.olena.refresh_from_db()
    assert world.olena.is_active is False


def test_access_ends_after_the_last_day_even_with_items_missing(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    time_machine.move_to(datetime(2026, 12, 21, 8, tzinfo=UTC), tick=False)
    paper = world.give(world.olena)
    leaving.start(world.technician, person_id=world.olena.pk, last_day=date(2026, 12, 25))
    # 25 December 23:30 in Kyiv: the last day is not over there.
    time_machine.move_to(datetime(2026, 12, 25, 21, 30, tzinfo=UTC), tick=False)
    assert leaving.end_access_after_last_day() == 0
    time_machine.move_to(datetime(2026, 12, 25, 22, 0, tzinfo=UTC), tick=False)
    assert leaving.end_access_after_last_day() == 1
    world.olena.refresh_from_db()
    assert not world.olena.is_active
    # She cannot sign any more, so the signature of IT is enough and the paper says why.
    equipment.receive(world.technician, paper.pk, condition="good", location=world.shelf)
    paper.refresh_from_db()
    assert paper.status == "returned"
    assert "access has already ended" in paper.unsigned_reason


def test_a_technician_cannot_end_the_access_of_a_manager(world: World) -> None:
    client = client_for(world.technician)
    for person in (world.manager, world.auditor, world.second_technician):
        body = {"person": person.pk, "last_day": "2030-01-31"}
        assert client.post("/api/offboardings/", body).json()["code"] == "manager_only"
    past = client.post("/api/offboardings/", {"person": world.olena.pk, "last_day": "2020-01-01"})
    assert past.json()["fields"]["last_day"][0]["code"] == "in_the_past"
    assert leaving.end_access_after_last_day() == 0


def test_nobody_decides_about_their_own_leaving(world: World) -> None:
    row = leaving.start(
        world.second_manager, person_id=world.manager.pk, last_day=date(2030, 1, 31)
    )
    for step in ("cancel", "complete"):
        answer = client_for(world.manager).post(f"/api/offboardings/{row.pk}/{step}/")
        assert answer.json()["code"] == "not_yourself"


def test_access_comes_back_only_after_the_leaving_is_cancelled(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    time_machine.move_to(datetime(2026, 12, 21, 8, tzinfo=UTC), tick=False)
    row = leaving.start(world.technician, person_id=world.olena.pk, last_day=date(2026, 12, 25))
    time_machine.move_to(datetime(2026, 12, 27, 8, tzinfo=UTC), tick=False)
    assert leaving.end_access_after_last_day() == 1
    url = f"/api/people/{world.olena.pk}/restore-access/"
    assert client_for(world.manager).post(url).json()["code"] == "still_leaving"
    leaving.cancel(world.manager, row.pk)
    assert client_for(world.manager).post(url).status_code == 200
    assert leaving.end_access_after_last_day() == 0


def test_a_count_finds_all_kinds_of_differences(world: World) -> None:
    here, gone, moving = world.asset(), world.asset(), world.asset()
    elsewhere = world.asset(location=world.desk)
    issued = world.give(world.taras).asset
    client = client_for(world.technician)
    count = client.post(
        "/api/stocktakes/", {"site": world.site.pk, "location": world.shelf.pk}
    ).json()
    assert count["counts"]["expected"] == 3
    url = f"/api/stocktakes/{count['id']}/"

    def scan(code: str) -> dict:  # type: ignore[type-arg]
        return client.post(f"{url}scan/", {"code": code}).json()  # type: ignore[no-any-return]

    assert scan(f"http://testserver/a/{here.tag}")["item"]["result"] == "found"
    assert scan(here.tag.lower())["first_time"] is False
    assert scan(elsewhere.serial)["item"]["result"] == "unexpected"
    assert scan(issued.tag)["item"]["recorded_holder"]["id"] == world.taras.pk
    assert scan("SOMETHING-ELSE")["item"]["result"] == "unknown"
    # Handed over while the count was running: not missing.
    world.offer(world.olena, moving)

    closed = client.post(f"{url}close/").json()
    assert closed["counts"] == {
        "expected": 3,
        "pending": 0,
        "found": 1,
        "missing": 1,
        "moved": 1,
        "unexpected": 2,
        "unknown": 1,
    }
    missing = client.get(f"{url}items/?result=missing").json()["results"]
    assert [row["code"] for row in missing] == [gone.tag]
    act = client.get(f"{url}act.csv/").content.decode("utf-8-sig")
    assert len(act.splitlines()) == 7
    late = client.post(f"{url}scan/", {"code": gone.tag})
    assert late.json()["code"] == "stocktake_closed"


def test_a_closed_count_cannot_be_edited(world: World) -> None:
    world.asset()
    count = services.start(world.technician, {"site": world.site})
    services.close(world.technician, count.pk)
    for action in (
        lambda: StocktakeItem.objects.update(result="found"),
        lambda: StocktakeItem.objects.create(
            stocktake=count, code="x", expected=False, result="unknown"
        ),
        lambda: Stocktake.objects.update(note="x"),
        lambda: Stocktake.objects.update(status="counting"),
    ):
        with pytest.raises(IntegrityError, match="is closed"), transaction.atomic():
            action()


def test_a_count_of_a_whole_office_may_include_desks(world: World) -> None:
    world.asset()
    world.give(world.olena)
    all_of_it = services.start(world.technician, {"site": world.site, "include_issued": True})
    assert all_of_it.items.count() == 2
    assert services.start(world.technician, {"site": world.site}).items.count() == 1
