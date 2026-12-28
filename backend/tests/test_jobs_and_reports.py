import os
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

from django.conf import settings
from django.core import mail as outbox
from django.core.management import call_command
from django.utils import timezone

from kitroom.core import jobs
from kitroom.core.mail import MAX_ATTEMPTS, send_next
from kitroom.core.models import OutboxEmail
from kitroom.equipment import services as equipment
from kitroom.tickets import services as tickets
from kitroom.tickets.models import Ticket
from tests.conftest import World, client_for


def test_a_failed_email_is_tried_again_later(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    world.offer(world.olena)
    now = timezone.now()
    with patch("kitroom.core.mail.send_mail", side_effect=OSError("no route")):
        for attempt in range(1, MAX_ATTEMPTS + 1):
            assert send_next() is True
            assert send_next() is False  # not at once
            now += timedelta(minutes=2**attempt + 1)
            time_machine.move_to(now)
    email = OutboxEmail.objects.get()
    assert email.failed_at is not None
    assert email.last_error == "OSError: no route"
    assert email.body == ""  # it may hold a link that still works
    assert send_next() is False


def test_the_worker_sends_and_forgets_the_text(world: World) -> None:
    world.offer(world.olena)
    call_command("worker", "--once")
    assert len(outbox.outbox) == 1
    assert OutboxEmail.objects.get().body == ""


def test_two_missed_deadlines_are_two_warnings(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    ticket = world.ticket(world.olena)
    tickets.assign(world.technician, ticket.pk, world.second_technician.pk)
    ticket.refresh_from_db()
    mails = OutboxEmail.objects.filter(subject__contains="Overdue")
    for due, expected in ((ticket.response_due, 1), (ticket.resolve_due, 2)):
        time_machine.move_to(due + timedelta(minutes=1))
        jobs.warn_about_overdue()
        jobs.warn_about_overdue()
        assert mails.count() == expected
    assert set(mails.values_list("recipient", flat=True)) == {world.second_technician.email}


def test_an_email_of_a_change_that_failed_is_never_sent(world: World) -> None:
    taken = world.give(world.taras).asset
    OutboxEmail.objects.all().delete()
    answer = client_for(world.technician).post(
        "/api/assignments/", {"holder": world.olena.pk, "assets": [world.asset().pk, taken.pk]}
    )
    assert answer.status_code == 409
    assert not OutboxEmail.objects.exists()


def test_overdue_is_reported_once(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    ticket = world.ticket(world.olena)
    time_machine.move_to(timezone.now() + timedelta(days=30))
    jobs.warn_about_overdue()
    jobs.warn_about_overdue()
    subject = f"[#{ticket.pk}] Overdue: {ticket.title}"
    receivers = OutboxEmail.objects.filter(subject=subject).values_list("recipient", flat=True)
    assert set(receivers) == {world.manager.email, world.second_manager.email}
    assert len(receivers) == 2


def test_a_solved_ticket_closes_by_itself(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    ticket = world.ticket(world.olena)
    tickets.move(world.technician, ticket.pk, "in_progress")
    tickets.move(world.technician, ticket.pk, "resolved")
    assert jobs.close_resolved_tickets() == 0
    time_machine.move_to(timezone.now() + timedelta(days=5, minutes=1))
    assert jobs.close_resolved_tickets() == 1
    assert Ticket.objects.get().status == "closed"


def test_one_broken_job_does_not_stop_the_others(world: World) -> None:
    done: list[str] = []

    def broken() -> int:
        raise RuntimeError("boom")

    def good() -> int:
        done.append("good")
        return 1

    fake: Any = {"broken": (timedelta(hours=1), broken), "good": (timedelta(hours=1), good)}
    with patch.object(jobs, "JOBS", fake):
        jobs.run_due()
        jobs.run_due()  # not due again
    assert done == ["good"]


def test_only_forgotten_files_are_removed(world: World) -> None:
    from tests.test_tickets import picture, upload

    upload(world, world.ticket(world.olena), "a.png", picture())
    folder = Path(settings.MEDIA_ROOT) / "tickets"
    kept = [file.name for file in folder.iterdir()]
    (folder / "orphan").write_bytes(b"x")
    (folder / "fresh").write_bytes(b"x")
    long_ago = (timezone.now() - timedelta(days=2)).timestamp()
    for name in ["orphan", *kept]:
        os.utime(folder / name, (long_ago, long_ago))
    jobs.clean_up()
    left = {file.name for file in folder.iterdir()}
    assert "orphan" not in left
    assert "fresh" in left
    assert client_for(world.olena).get("/api/tickets/").status_code == 200


def test_warranty_report_and_digest(world: World) -> None:
    today = timezone.localdate()
    soon = world.asset(warranty_until=today + timedelta(days=10))
    world.asset(warranty_until=today + timedelta(days=200))
    world.asset(warranty_until=today - timedelta(days=1))
    rows = client_for(world.auditor).get("/api/assets/?warranty_days=30").json()["results"]
    assert [row["tag"] for row in rows] == [soon.tag]
    jobs.warranty_digest()
    jobs.warranty_digest()
    emails = OutboxEmail.objects.filter(recipient=world.manager.email)
    assert emails.count() == 1
    assert soon.tag in emails.get().body


def test_reliability_is_counted_per_hundred(world: World) -> None:
    for number in range(4):
        paper = world.give(world.olena)
        if number < 2:
            world.ticket(world.olena, asset=paper.asset)
    equipment.start_repair(world.technician, world.asset().pk, "Fan")
    rows = client_for(world.auditor).get("/api/reports/reliability/").json()
    assert rows[0]["assets"] == 5
    assert (rows[0]["problems"], rows[0]["repairs"]) == (2, 1)
    assert rows[0]["problems_per_100"] == 40.0
    few = client_for(world.auditor).get("/api/reports/reliability/?min_assets=6").json()
    assert few == []


def test_the_desk_counts(world: World) -> None:
    world.offer(world.olena)
    world.give(world.taras)
    world.ticket(world.olena)
    desk = client_for(world.technician).get("/api/reports/desk/").json()
    assert (desk["offers_waiting"], desk["tickets_unassigned"]) == (1, 1)
    assert (desk["assets"]["awaiting"], desk["assets"]["issued"]) == (1, 1)
    ledger = client_for(world.auditor).get("/api/reports/ledger/").json()
    assert ledger == {"ok": True, "assets": 2, "movements": 5, "differences": []}
