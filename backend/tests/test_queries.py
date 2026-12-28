"""The number of database queries must not grow with the number of rows (no N+1)."""

from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from kitroom.leaving import services as leaving
from kitroom.stocktakes import services as stocktakes
from kitroom.tickets import services as tickets
from tests.conftest import World, client_for


def fill(world: World, times: int, mark: str) -> None:
    for number in range(times):
        person = world.person(f"Person {mark} {number}")
        paper = world.give(person)
        world.offer(world.olena)
        world.give(world.olena)
        ticket = world.ticket(person, asset=paper.asset)
        tickets.move(world.technician, ticket.pk, "in_progress")
        world.ticket(world.olena)
        shared = world.common  # type: ignore[attr-defined]
        tickets.comment(world.technician, shared.pk, body="Hello", internal=number % 2 == 0)
        leaving.start(world.technician, person_id=person.pk, last_day=date(2030, 1, 1))
        stocktakes.start(world.technician, {"site": world.site})


STAFF = [
    "/api/assets/",
    "/api/assets/?q=dell+person",
    "/api/assets/export.csv/",
    "/api/assets/labels/?ids=" + ",".join(map(str, range(1, 200))),
    "/api/assignments/",
    "/api/people/",
    "/api/tickets/",
    "/api/tickets/?overdue=true",
    "/api/tickets/{ticket}/",
    "/api/offboardings/",
    "/api/offboardings/{offboarding}/",
    "/api/stocktakes/",
    "/api/stocktakes/{stocktake}/items/",
    "/api/locations/",
    "/api/models/",
    "/api/reports/desk/",
    "/api/reports/reliability/",
]
OWN = ["/api/my/kit/", "/api/tickets/", "/api/tickets/{ticket}/", "/api/tokens/"]


@pytest.mark.parametrize(
    ("who", "address"), [("technician", one) for one in STAFF] + [("olena", one) for one in OWN]
)
def test_queries_do_not_grow(world: World, who: str, address: str) -> None:
    world.common = world.ticket(world.olena)  # type: ignore[attr-defined]
    fill(world, 2, "a")
    taras_leaves = leaving.start(
        world.technician, person_id=world.taras.pk, last_day=date(2030, 1, 1)
    )
    count = stocktakes.start(world.technician, {"site": world.site, "include_issued": True})
    path = address.format(
        ticket=world.common.pk,  # type: ignore[attr-defined]
        offboarding=taras_leaves.pk,
        stocktake=count.pk,
    )
    client = client_for(getattr(world, who))

    def queries() -> int:
        client.get(path)  # the first call may fill caches
        with CaptureQueriesContext(
            connection,
        ) as captured:
            assert client.get(path).status_code == 200
        return len(captured)

    few = queries()
    fill(world, 6, "b")
    assert queries() == few
    assert few <= 12
