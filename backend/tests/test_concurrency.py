"""Two people press the button at the same moment. Real threads, real connections."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from threading import Barrier, Thread
from typing import Any

from django.db import IntegrityError, connection

from kitroom.core.errors import DomainError
from kitroom.core.jobs import claim
from kitroom.equipment import importing, ledger, services
from kitroom.equipment.models import Asset, Assignment
from kitroom.people import services as people
from kitroom.people.models import Invitation, User
from kitroom.stocktakes import services as stocktakes
from kitroom.stocktakes.models import StocktakeItem
from tests.conftest import World


def together(*actions: Callable[[], Any]) -> list[Any]:
    """Runs every action in its own thread and connection, started at one moment."""
    barrier = Barrier(len(actions))
    results: list[Any] = [None] * len(actions)

    def run(index: int, action: Callable[[], Any]) -> None:
        try:
            connection.ensure_connection()
            barrier.wait(timeout=20)
            results[index] = action()
        except Exception as error:
            results[index] = error
        finally:
            connection.close()

    threads = [Thread(target=run, args=pair, daemon=True) for pair in enumerate(actions)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
        assert not thread.is_alive(), "The transactions wait for each other for ever"
    return results


def codes(results: list[Any]) -> list[str]:
    return sorted(
        result.code if isinstance(result, DomainError) else type(result).__name__
        for result in results
    )


@contextmanager
def _without_trigger(table: str, trigger: str) -> Iterator[None]:
    with connection.cursor() as cursor:
        cursor.execute(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}")
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute(f"ALTER TABLE {table} ENABLE TRIGGER {trigger}")


def test_eight_technicians_hand_over_the_same_laptop(committed_world: World) -> None:
    world = committed_world
    asset = world.asset()
    receivers = [world.person(f"Person {number}") for number in range(8)]
    results = together(
        *(
            lambda person=person: services.issue(
                world.technician, holder_id=person.pk, asset_ids=[asset.pk]
            )
            for person in receivers
        )
    )
    assert codes(results) == ["list", *["not_in_stock"] * 7]
    assert Assignment.objects.open().filter(asset=asset).count() == 1
    assert not ledger.differences()


def test_the_index_alone_stops_a_second_holder(committed_world: World) -> None:
    """No locks, no checks of the application, and no trigger that would refuse a paper without a
    movement: only the index is left."""
    world = committed_world
    asset = world.asset()
    with _without_trigger("equipment_assignment", "assignment_matches_asset"):
        results = together(
            *(
                lambda person=person: Assignment.objects.create(
                    asset=asset, holder=person, issued_by=world.technician
                )
                for person in (world.olena, world.taras)
            )
        )
    assert sorted(type(one).__name__ for one in results) == ["Assignment", "IntegrityError"]
    error = next(one for one in results if isinstance(one, IntegrityError))
    assert "one_open_assignment_per_asset" in str(error)


def test_kits_that_overlap_do_not_deadlock(committed_world: World) -> None:
    world = committed_world
    first, second = world.asset(), world.asset()
    results = together(
        lambda: services.issue(
            world.technician, holder_id=world.olena.pk, asset_ids=[first.pk, second.pk]
        ),
        lambda: services.issue(
            world.second_technician, holder_id=world.taras.pk, asset_ids=[second.pk, first.pk]
        ),
    )
    assert codes(results) == ["list", "not_in_stock"]


def test_both_sides_sign_the_return_at_once(committed_world: World) -> None:
    world = committed_world
    paper = world.give(world.olena)
    results = together(
        lambda: services.start_return(world.olena, paper.pk),
        lambda: services.receive(
            world.technician, paper.pk, condition="good", location=world.shelf
        ),
    )
    paper.refresh_from_db()
    if paper.status == "returning":  # IT came first, her click then found a changed paper
        assert codes(results) == ["Assignment", "already_changed"]
        services.confirm_return(world.olena, paper.pk)
        paper.refresh_from_db()
    assert paper.status == "returned"
    assert not ledger.differences()


def test_two_managers_remove_each_other(committed_world: World) -> None:
    world = committed_world
    results = together(
        lambda: people.revoke_access(world.manager, world.second_manager.pk, "x"),
        lambda: people.revoke_access(world.second_manager, world.manager.pk, "x"),
    )
    assert codes(results) == ["User", "access_changed"]
    assert User.objects.filter(role="manager", is_active=True).count() == 1


def test_an_invitation_does_not_slip_past_a_revocation(committed_world: World) -> None:
    world = committed_world
    for number in range(5):
        technician = world.person(f"Temp {number}", "technician")
        together(
            partial(people.invite, technician, world.olena.pk),
            partial(people.revoke_access, world.manager, technician.pk, "Fired"),
        )
        left = Invitation.objects.filter(issued_by=technician, accepted_at=None, revoked_at=None)
        assert not left.exists()


def test_the_same_file_is_imported_once(committed_world: World) -> None:
    world = committed_world
    text = (
        "tag,category,manufacturer,model,site,location\n"
        "IMP-1,Laptop,Dell,Latitude 5450,Kyiv,Storeroom\n"
    )
    batch = importing.preview(world.technician, "a.csv", text.encode())
    other = importing.preview(world.technician, "b.csv", text.encode())
    results = together(
        lambda: importing.apply(world.technician, batch.pk, skip_invalid=False),
        lambda: importing.apply(world.technician, batch.pk, skip_invalid=False),
        lambda: importing.apply(world.second_technician, other.pk, skip_invalid=False),
    )
    assert sum(not isinstance(one, Exception) for one in results) == 1
    assert Asset.objects.filter(tag="IMP-1").count() == 1


def test_two_phones_scan_the_same_label(committed_world: World) -> None:
    world = committed_world
    asset = world.asset()
    count = stocktakes.start(world.technician, {"site": world.site})
    results = together(
        lambda: stocktakes.scan(world.technician, count.pk, asset.tag),
        lambda: stocktakes.scan(world.second_technician, count.pk, asset.tag),
        lambda: stocktakes.scan(world.technician, count.pk, "STRANGE"),
        lambda: stocktakes.scan(world.second_technician, count.pk, "strange"),
    )
    assert sorted(first for _, first in results) == [False, False, True, True]
    assert StocktakeItem.objects.filter(stocktake=count).count() == 2


def test_a_job_runs_in_one_worker(committed_world: World) -> None:
    from datetime import timedelta

    claim("other", timedelta(hours=1))
    results = together(*(lambda: claim("report", timedelta(hours=1)) for _ in range(4)))
    assert sorted(results) == [False, False, False, True]
