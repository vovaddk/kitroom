"""The main path: hand-over, confirmation, return, history."""

import pytest
from django.core import mail

from kitroom.core.errors import DomainError
from kitroom.core.models import OutboxEmail
from kitroom.equipment import ledger, services
from kitroom.equipment.models import Asset, Assignment, Movement
from tests.conftest import World, client_for


def kinds(asset: Asset) -> list[str]:
    return list(asset.movements.order_by("seq").values_list("kind", flat=True))


def test_the_whole_path_through_the_api(world: World) -> None:
    it, olena = client_for(world.technician), client_for(world.olena)
    asset = it.post(
        "/api/assets/",
        {"tag": "KR-9001", "serial": "ABC", "model": world.model.pk, "location": world.shelf.pk},
    ).json()
    assert asset["state"] == "in_stock"

    issued = it.post("/api/assignments/", {"holder": world.olena.pk, "assets": [asset["id"]]})
    assert issued.status_code == 201
    paper = issued.json()["created"][0]
    assert paper["status"] == "pending"
    # Until she confirms, the thing is not hers.
    assert it.get(f"/api/assets/{asset['id']}/").json()["holder"] is None

    waiting = olena.get("/api/my/kit/?status=pending").json()["results"]
    assert [one["id"] for one in waiting] == [paper["id"]]
    confirmed = olena.post("/api/my/kit/confirm/", {"ids": [paper["id"]]}).json()
    assert confirmed[0]["status"] == "active"
    assert it.get(f"/api/assets/{asset['id']}/").json()["holder"]["id"] == world.olena.pk

    returning = olena.post(f"/api/my/kit/{paper['id']}/start-return/", {}).json()
    assert returning["status"] == "returning"
    done = it.post(
        f"/api/assignments/{paper['id']}/receive/",
        {"condition": "good", "location": world.desk.pk},
    ).json()
    assert done["status"] == "returned"

    after = it.get(f"/api/assets/{asset['id']}/").json()
    assert (after["state"], after["holder"]) == ("in_stock", None)
    assert after["location"]["id"] == world.desk.pk
    history = it.get(f"/api/assets/{asset['id']}/history/").json()["results"]
    assert [row["kind"] for row in reversed(history)] == [
        "registered",
        "offered",
        "confirmed",
        "return_started",
        "returned",
    ]
    assert it.get(f"/api/assets/{asset['id']}/verify/").json()["ok"] is True


def test_the_person_confirms_when_it_receives_first(world: World) -> None:
    paper = world.give(world.olena)
    services.receive(world.technician, paper.pk, condition="good", location=world.shelf)
    paper.refresh_from_db()
    assert paper.status == "returning"
    assert OutboxEmail.objects.filter(recipient=world.olena.email).count() == 2

    services.confirm_return(world.olena, paper.pk)
    paper.refresh_from_db()
    assert paper.status == "returned"
    assert not ledger.differences()


def test_the_person_can_disagree_with_a_recorded_return(world: World) -> None:
    paper = world.give(world.olena)
    services.receive(
        world.technician, paper.pk, condition="damaged", location=world.shelf, note="Cracked"
    )
    response = client_for(world.olena).post(f"/api/my/kit/{paper.pk}/stop-return/", {})
    assert response.status_code == 400  # a reason is needed
    client_for(world.olena).post(f"/api/my/kit/{paper.pk}/stop-return/", {"reason": "Not me"})
    paper.refresh_from_db()
    assert paper.status == "active"
    assert paper.received_by is None
    assert paper.asset.state == "issued"


def test_a_damaged_thing_goes_to_repair(world: World) -> None:
    paper = world.give(world.olena)
    services.start_return(world.olena, paper.pk)
    services.receive(
        world.technician, paper.pk, condition="damaged", location=world.shelf, note="No sound"
    )
    assert kinds(paper.asset)[-2:] == ["returned", "repair_started"]
    assert Asset.objects.get(pk=paper.asset_id).state == "in_repair"


def test_damage_must_be_described(world: World) -> None:
    paper = world.give(world.olena)
    response = client_for(world.technician).post(
        f"/api/assignments/{paper.pk}/receive/",
        {"condition": "damaged", "location": world.shelf.pk},
    )
    assert response.json()["fields"]["note"][0]["code"] == "required"


def test_declined_and_cancelled_offers_go_back_to_stock(world: World) -> None:
    first, second = world.offer(world.olena), world.offer(world.olena)
    services.decline(world.olena, first.pk, "I asked for a Mac")
    services.cancel_offer(world.technician, second.pk, "Wrong person")
    assert set(Asset.objects.values_list("state", flat=True)) == {"in_stock"}
    # The things can be handed over again.
    services.issue(
        world.technician, holder_id=world.taras.pk, asset_ids=[first.asset_id, second.asset_id]
    )
    assert not ledger.differences()


def test_a_kit_is_handed_over_whole_or_not_at_all(world: World) -> None:
    free, taken = world.asset(), world.asset()
    world.give(world.taras, taken)
    with pytest.raises(DomainError) as error:
        services.issue(world.technician, holder_id=world.olena.pk, asset_ids=[free.pk, taken.pk])
    assert error.value.code == "not_in_stock"
    assert error.value.meta == {"tags": [taken.tag]}
    free.refresh_from_db()
    assert free.state == "in_stock"


def test_nobody_signs_both_sides(world: World) -> None:
    asset = world.asset()
    with pytest.raises(DomainError, match="colleague"):
        services.issue(world.technician, holder_id=world.technician.pk, asset_ids=[asset.pk])
    own = services.issue(
        world.second_technician, holder_id=world.technician.pk, asset_ids=[asset.pk]
    )[0]
    services.confirm(world.technician, [own.pk])
    with pytest.raises(DomainError, match="colleague"):
        services.receive(world.technician, own.pk, condition="good", location=world.shelf)
    with pytest.raises(DomainError, match="colleague"):
        services.mark_lost(world.technician, asset.pk, "Gone")


def test_an_auditor_gets_no_equipment(world: World) -> None:
    with pytest.raises(DomainError) as error:
        services.issue(world.technician, holder_id=world.auditor.pk, asset_ids=[world.asset().pk])
    assert error.value.code == "auditor_reads_only"


def test_only_a_manager_closes_a_return_without_the_signature(world: World) -> None:
    paper = world.give(world.olena)
    url = f"/api/assignments/{paper.pk}/close-unsigned/"
    early = client_for(world.manager).post(url, {"reason": "On holiday"})
    assert early.json()["code"] == "already_changed"  # nothing is being returned
    services.receive(world.technician, paper.pk, condition="good", location=world.shelf)
    assert client_for(world.technician).post(url, {"reason": "Busy"}).status_code == 403
    done = client_for(world.manager).post(url, {"reason": "On holiday"}).json()
    assert done["status"] == "returned"
    assert done["unsigned_reason"] == "On holiday"
    assert done["holder_returned_at"] is None


def test_lost_ends_the_hand_over_and_found_brings_it_back(world: World) -> None:
    paper = world.give(world.olena)
    services.mark_lost(world.manager, paper.asset_id, "Left in a taxi")
    paper.refresh_from_db()
    assert paper.status == "lost"
    services.mark_found(world.technician, paper.asset_id, "The driver called", world.desk)
    asset = Asset.objects.get(pk=paper.asset_id)
    assert (asset.state, asset.location) == ("in_stock", world.desk)
    assert not ledger.differences()


def test_steps_that_make_no_sense_are_refused(world: World) -> None:
    paper = world.offer(world.olena)
    for step in (services.start_repair, services.retire, services.mark_lost):
        with pytest.raises(DomainError) as error:
            step(world.manager, paper.asset_id, "Because")
        assert error.value.code == "wrong_state"
    services.confirm(world.olena, [paper.pk])
    with pytest.raises(DomainError) as error:
        services.confirm(world.olena, [paper.pk])
    assert error.value.code == "already_changed"


def test_confirming_a_foreign_offer_does_nothing(world: World) -> None:
    mine, foreign = world.offer(world.olena), world.offer(world.taras)
    response = client_for(world.olena).post("/api/my/kit/confirm/", {"ids": [mine.pk, foreign.pk]})
    assert response.status_code == 404
    assert set(Assignment.objects.values_list("status", flat=True)) == {"pending"}


def test_describing_a_thing_does_not_move_it(world: World) -> None:
    asset = world.asset()
    response = client_for(world.technician).patch(
        f"/api/assets/{asset.pk}/", {"notes": "New battery", "state": "lost"}
    )
    assert response.json()["notes"] == "New battery"
    assert response.json()["state"] == "in_stock"
    assert kinds(asset) == ["registered", "corrected"]


def test_taken_tag_and_serial_are_named(world: World) -> None:
    asset = world.asset()
    body = {"model": world.model.pk, "location": world.shelf.pk}
    client = client_for(world.technician)
    tag = client.post("/api/assets/", {**body, "tag": asset.tag.lower(), "serial": ""})
    assert tag.json()["fields"]["tag"][0]["code"] == "unique"
    serial = client.post("/api/assets/", {**body, "tag": "NEW-1", "serial": asset.serial.lower()})
    assert serial.json()["fields"]["serial"][0]["code"] == "unique"


def test_emails_wait_for_the_worker(world: World) -> None:
    from kitroom.core.mail import send_next

    world.olena.language = "uk"
    world.olena.save()
    world.offer(world.olena)
    assert not mail.outbox
    while send_next():
        pass
    assert mail.outbox[0].subject == "Підтвердьте, що ви отримали техніку"
    assert "http://testserver/kit" in mail.outbox[0].body
    assert OutboxEmail.objects.get().body == ""


def test_a_correction_shows_what_it_was_before(world: World) -> None:
    paper = world.give(world.olena)
    old = paper.asset.tag
    client = client_for(world.technician)
    url = f"/api/assets/{paper.asset_id}/"
    changed = client.patch(url, {"tag": "KR-9000", "warranty_until": "2030-01-31", "notes": ""})
    assert changed.json()["tag"] == "KR-9000"
    step = client.get(f"{url}history/").json()["results"][0]
    assert (step["kind"], step["actor"]["id"]) == ("corrected", world.technician.pk)
    assert step["changes"] == {"tag": [old, "KR-9000"], "warranty_until": ["", "2030-01-31"]}
    assert (step["to_state"], step["to_holder"]["id"]) == ("issued", world.olena.pk)
    before = Movement.objects.count()
    client.patch(url, {"tag": "KR-9000"})  # the same value again is not a change
    assert Movement.objects.count() == before
    assert not ledger.differences()


def test_a_name_that_exists_is_a_field_error(world: World) -> None:
    client = client_for(world.technician)
    model = {"category": world.model.category_id, "manufacturer": "dell", "name": "latitude 5450"}
    place = {"site": world.site.pk, "name": "STOREROOM"}
    for address, body in (
        ("categories", {"name": "laptop"}),
        ("models", model),
        ("locations", place),
    ):
        answer = client.post(f"/api/{address}/", body)
        assert answer.status_code == 400, address
        assert answer.json()["fields"]["name"][0]["code"] == "unique"


def test_a_strange_number_in_the_address_is_not_found(world: World) -> None:
    for tag in ("%00", "A%20B", "%D0%AF"):
        assert client_for(world.technician).get(f"/api/assets/by-tag/{tag}/").status_code == 404
