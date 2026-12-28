"""The database refuses wrong data even when the application is not asked.

Every test here goes around the services on purpose.
"""

from collections.abc import Callable

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.utils import timezone

from kitroom.equipment import ledger
from kitroom.equipment.models import Asset, Assignment, Movement
from tests.conftest import World


def refused(action: Callable[[], object], match: str | None = None) -> None:
    with pytest.raises(IntegrityError, match=match), transaction.atomic():
        action()


def sql(statement: str, *params: str | int) -> None:
    with connection.cursor() as cursor:
        cursor.execute(statement, params)


def test_a_thing_cannot_be_with_two_people(world: World) -> None:
    paper = world.give(world.olena)
    refused(
        lambda: Assignment.objects.create(
            asset=paper.asset, holder=world.taras, issued_by=world.technician
        ),
        "one_open_assignment_per_asset",
    )


def test_the_state_changes_only_through_a_movement(world: World) -> None:
    asset = world.asset()
    refused(lambda: Asset.objects.filter(pk=asset.pk).update(state="lost"), "through a movement")
    refused(
        lambda: Asset.objects.filter(pk=asset.pk).update(state="issued", holder=world.olena),
        "through a movement",
    )
    refused(lambda: Asset.objects.filter(pk=asset.pk).update(location=world.desk))
    Asset.objects.filter(pk=asset.pk).update(notes="Allowed")


def test_history_is_never_rewritten(world: World) -> None:
    world.give(world.olena)
    refused(lambda: Movement.objects.update(note="x"), "never changed")
    refused(lambda: sql("DELETE FROM equipment_movement"), "never changed")
    sql("SET CONSTRAINTS ALL IMMEDIATE")
    refused(lambda: sql("TRUNCATE equipment_movement CASCADE"), "never changed")


def test_a_movement_must_continue_the_history(world: World) -> None:
    asset = world.asset()

    def movement(**more: object) -> Movement:
        data = {
            "asset": asset,
            "seq": 2,
            "kind": "repair_started",
            "from_state": "in_stock",
            "to_state": "in_repair",
            "from_location": asset.location,
            "to_location": asset.location,
            **more,
        }
        return Movement.objects.create(**data)

    refused(lambda: movement(seq=3), "does not continue")
    refused(lambda: movement(seq=1), "movement_seq_unique")
    refused(lambda: movement(from_location=world.desk), "does not continue")
    refused(lambda: movement(kind="repair_finished", from_state="in_repair", to_state="in_stock"))
    refused(lambda: movement(to_state="retired"), "movement_step_allowed")
    refused(lambda: movement(kind="lost", to_state="lost", to_holder=world.olena))
    movement()
    asset.refresh_from_db()
    assert asset.state == "in_repair"


def test_a_thing_without_history_cannot_be_committed(world: World) -> None:
    def create() -> None:
        Asset.objects.create(tag="GHOST", model=world.model, location=world.shelf)
        sql("SET CONSTRAINTS asset_has_history IMMEDIATE")

    refused(create, "has no history")
    refused(
        lambda: Asset.objects.create(
            tag="GHOST", model=world.model, location=world.shelf, state="in_stock"
        ),
        "first movement",
    )


def test_a_signed_paper_stays_as_it_is(world: World) -> None:
    paper = world.give(world.olena)
    papers = Assignment.objects.filter(pk=paper.pk)
    refused(lambda: papers.update(holder=world.taras), "cannot be rewritten")
    refused(lambda: papers.update(confirmed_at=timezone.now()), "cannot be rewritten")
    refused(lambda: sql("DELETE FROM equipment_assignment"), "cannot be rewritten")
    # A return needs both signatures or a written reason.
    refused(
        lambda: papers.update(
            status="returned",
            closed_at=timezone.now(),
            received_at=timezone.now(),
            received_by=world.technician,
            condition="good",
        ),
        "assignment_returned_is_signed",
    )


def test_the_check_finds_changes_made_behind_its_back(world: World) -> None:
    good, bad = world.give(world.olena), world.asset()
    assert not ledger.differences()
    sql("SET CONSTRAINTS ALL IMMEDIATE")
    sql("ALTER TABLE equipment_asset DISABLE TRIGGER asset_state_guard")
    Asset.objects.filter(pk=bad.pk).update(state="retired")
    assert [(row.tag, row.problem) for row in ledger.differences()] == [(bad.tag, "state")]
    Asset.objects.filter(pk=good.asset_id).update(holder=world.taras)
    found = {(row.tag, row.problem) for row in ledger.differences(good.asset_id)}
    assert found == {(good.asset.tag, "state"), (good.asset.tag, "assignment")}


def test_audit_rows_are_append_only(world: World) -> None:
    ticket = world.ticket(world.olena)
    refused(lambda: ticket.events.update(note="x"), "never changed")
    with pytest.raises(DatabaseError), transaction.atomic():
        ticket.events.all().delete()


@pytest.mark.parametrize(
    "table",
    [
        "tickets_ticketevent",
        "tickets_comment",
        "people_accessevent",
        "stocktakes_stocktake",
        "stocktakes_stocktakeitem",
    ],
)
def test_no_history_can_be_emptied(world: World, table: str) -> None:
    sql("SET CONSTRAINTS ALL IMMEDIATE")
    refused(lambda: sql(f"TRUNCATE {table} CASCADE"), "never changed")


def test_a_thing_does_not_slip_to_somebody_else(world: World) -> None:
    paper = world.give(world.olena)
    asset = Asset.objects.get(pk=paper.asset_id)

    def slip() -> None:
        Movement.objects.create(
            asset=asset,
            seq=asset.last_seq + 1,
            kind="relocated",
            from_state="issued",
            to_state="issued",
            from_holder=world.olena,
            to_holder=world.taras,
            from_location=asset.location,
            to_location=asset.location,
        )

    refused(slip, "movement_keeps_the_holder")


def test_the_paper_and_the_thing_cannot_disagree(world: World) -> None:
    """Compared at the end of a transaction; the tests ask for it earlier."""
    paper = world.give(world.olena)
    sql("SET CONSTRAINTS ALL IMMEDIATE")
    sql("SET CONSTRAINTS ALL DEFERRED")

    def close_without_a_movement() -> None:
        Assignment.objects.filter(pk=paper.pk).update(status="lost", closed_at=timezone.now())
        sql("SET CONSTRAINTS ALL IMMEDIATE")

    def paper_without_a_movement() -> None:
        Assignment.objects.create(
            asset=world.asset(), holder=world.taras, issued_by=world.technician
        )
        sql("SET CONSTRAINTS ALL IMMEDIATE")

    refused(close_without_a_movement, "does not match the state")
    refused(paper_without_a_movement, "does not match the state")


def test_a_line_cannot_be_moved_into_a_closed_count(world: World) -> None:
    from kitroom.stocktakes import services as stocktakes
    from kitroom.stocktakes.models import StocktakeItem

    asset = world.asset()
    closed = stocktakes.start(world.technician, {"site": world.site})
    stocktakes.close(world.technician, closed.pk)
    running = stocktakes.start(world.technician, {"site": world.site})
    line = StocktakeItem.objects.filter(stocktake=running, asset=asset)
    refused(lambda: line.update(stocktake=closed), "is closed")
