from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from kitroom.core.errors import DomainError
from kitroom.core.models import OutboxEmail
from kitroom.people.models import Holiday
from kitroom.tickets import services
from kitroom.tickets.models import Attachment, Ticket, TicketStatus
from tests.conftest import World, client_for

MONDAY_10 = datetime(2026, 12, 21, 8, 0, tzinfo=UTC)  # 10:00 in Kyiv


def picture(kind: str = "PNG", size: tuple[int, int] = (8, 8)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", size, "navy").save(buffer, kind)
    return buffer.getvalue()


def upload(world: World, ticket: Ticket, name: str, content: bytes, kind: str = "x/y") -> Any:
    file = SimpleUploadedFile(name, content, kind)
    return client_for(world.olena).post(
        f"/api/tickets/{ticket.pk}/files/", {"files": [file]}, format="multipart"
    )


# --- Status ------------------------------------------------------------------------------------


def test_the_usual_life_of_a_ticket(world: World) -> None:
    olena, it = client_for(world.olena), client_for(world.technician)
    paper = world.give(world.olena)
    ticket = olena.post(
        "/api/tickets/",
        {
            "kind": "problem",
            "title": "No sound",
            "description": "Since the update",
            "asset": paper.asset_id,
        },
    ).json()
    url = f"/api/tickets/{ticket['id']}/"
    assert ticket["next_steps"] == ["cancelled"]

    taken = it.post(f"{url}move/", {"status": "in_progress"}).json()
    assert taken["assignee"]["id"] == world.technician.pk
    assert taken["first_response_at"]
    assert it.post(f"{url}move/", {"status": "waiting"}).json()["code"] == "note_required"
    it.post(f"{url}move/", {"status": "waiting", "note": "Which program?"})
    # An answer of the person brings the ticket back to work.
    answered = olena.post(f"{url}comments/", {"body": "Zoom"}, format="multipart").json()
    assert answered["status"] == "in_progress"
    it.post(f"{url}move/", {"status": "resolved"})
    assert olena.post(f"{url}move/", {"status": "closed"}).json()["status"] == "closed"
    assert it.post(f"{url}move/", {"status": "in_progress"}).json()["code"] == "step_not_allowed"
    late = olena.post(f"{url}comments/", {"body": "One more"}, format="multipart")
    assert late.json()["code"] == "ticket_closed"


@pytest.mark.parametrize("start", TicketStatus.values)
@pytest.mark.parametrize("target", TicketStatus.values)
def test_only_listed_steps_work(world: World, start: str, target: str) -> None:
    now = timezone.now()
    for actor, steps in (
        (world.technician, services.IT_STEPS),
        (world.olena, services.REQUESTER_STEPS),
    ):
        ticket = world.ticket(world.olena)
        Ticket.objects.filter(pk=ticket.pk).update(
            status=start,
            paused_at=now if start == "waiting" else None,
            resolved_at=now if start == "resolved" else None,
        )
        if target in steps[start]:
            assert services.move(actor, ticket.pk, target, "Because").status == target
        else:
            with pytest.raises(DomainError, match="not possible"):
                services.move(actor, ticket.pk, target, "Because")


def test_an_employee_reports_only_their_own_equipment(world: World) -> None:
    foreign = world.give(world.taras)
    body = {"kind": "problem", "title": "x", "description": "x"}
    client = client_for(world.olena)
    for field, value in (("asset", foreign.asset_id), ("requester", world.taras.pk)):
        answer = client.post("/api/tickets/", {**body, field: value})
        assert answer.json()["fields"][field][0]["code"] == "does_not_exist"
    assert not Ticket.objects.exists()
    answer = client.post("/api/tickets/", {**body, "priority": "urgent"})
    assert answer.json()["code"] == "urgent_by_it"
    for_him = client_for(world.technician).post(
        "/api/tickets/",
        {**body, "requester": world.taras.pk, "asset": foreign.asset_id, "priority": "urgent"},
    )
    assert for_him.json()["requester"]["id"] == world.taras.pk


def test_tickets_go_only_to_it(world: World) -> None:
    ticket = world.ticket(world.olena)
    url = f"/api/tickets/{ticket.pk}/assign/"
    client = client_for(world.manager)
    assert client.post(url, {"assignee": world.taras.pk}).json()["code"] == "not_it"
    assert client.post(url, {"assignee": world.auditor.pk}).json()["code"] == "not_it"
    client.post(url, {"assignee": world.technician.pk})
    assert OutboxEmail.objects.filter(recipient=world.technician.email).count() == 1


# --- Internal notes ----------------------------------------------------------------------------


def test_an_internal_note_leaves_no_trace_for_the_person(world: World) -> None:
    ticket = world.ticket(world.olena)
    olena = client_for(world.olena)
    url = f"/api/tickets/{ticket.pk}/"
    detail, rows = olena.get(url).content, olena.get("/api/tickets/").content
    emails = OutboxEmail.objects.count()

    note = client_for(world.technician).post(
        f"{url}comments/",
        {
            "body": "She drops it all the time",
            "internal": True,
            "files": [SimpleUploadedFile("proof.png", picture())],
        },
        format="multipart",
    )
    assert note.json()["comments"][0]["internal"] is True
    hidden = Attachment.objects.get()

    assert olena.get(url).content == detail  # byte for byte the same answer
    assert olena.get("/api/tickets/").content == rows
    assert olena.get(f"/api/attachments/{hidden.pk}/").status_code == 404
    assert OutboxEmail.objects.count() == emails
    assert client_for(world.auditor).get(url).json()["comments"][0]["internal"] is True


def test_an_employee_cannot_write_internal_notes(world: World) -> None:
    ticket = world.ticket(world.olena)
    answer = client_for(world.olena).post(
        f"/api/tickets/{ticket.pk}/comments/", {"body": "x", "internal": True}, format="multipart"
    )
    assert answer.json()["code"] == "internal_by_it"


def test_hidden_files_do_not_use_up_the_limit_of_the_person(world: World) -> None:
    settings.ATTACHMENTS_PER_TICKET, before = 2, settings.ATTACHMENTS_PER_TICKET
    try:
        ticket = world.ticket(world.olena)
        files = [SimpleUploadedFile(f"{n}.png", picture()) for n in range(2)]
        services.comment(world.technician, ticket.pk, body="x", internal=True, uploads=list(files))
        assert upload(world, ticket, "a.png", picture()).status_code == 201
        assert upload(world, ticket, "b.png", picture()).status_code == 201
        assert upload(world, ticket, "c.png", picture()).json()["code"] == "too_many_files"
    finally:
        settings.ATTACHMENTS_PER_TICKET = before


# --- Attachments -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "content", "stored_name", "stored_type"),
    [
        ("photo.png", picture(), "photo.png", "image/png"),
        ("photo.png", picture("JPEG"), "photo.jpg", "image/jpeg"),
        ("log.html", b"<script>alert(1)</script>", "log.txt", "text/plain"),
        ("../../etc/passwd", b"text", "passwd.txt", "text/plain"),
        ("звіт.pdf", b"%PDF-1.7\n...\n%%EOF\n", "звіт.pdf", "application/pdf"),
    ],
)
def test_the_type_comes_from_the_content(
    world: World, name: str, content: bytes, stored_name: str, stored_type: str
) -> None:
    ticket = world.ticket(world.olena)
    saved = upload(world, ticket, name, content).json()["attachments"][0]
    assert (saved["name"], saved["content_type"]) == (stored_name, stored_type)
    answer = client_for(world.olena).get(f"/api/attachments/{saved['id']}/")
    assert b"".join(answer.streaming_content) == content  # type: ignore[attr-defined]
    assert answer["Content-Type"].startswith(stored_type)
    assert answer["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in answer["Content-Security-Policy"]
    inline = answer["Content-Disposition"].startswith("inline")
    assert inline == stored_type.startswith("image/")
    path = Path(Attachment.objects.get().file.path)
    assert path.suffix == ""
    assert Path(settings.MEDIA_ROOT) in path.parents


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"MZ\x90\x00\x03\x00", "type_not_allowed"),
        (b"PK\x03\x04\xff\xff", "type_not_allowed"),
        (b"GIF89a\x01\x00\x01\x00\x80\x00\x00", "type_not_allowed"),
        (picture(size=(400, 400))[:-40], "broken_file"),
        (b"%PDF-1.7 \xff\xfe without an end", "type_not_allowed"),
        (picture(size=(9000, 9000)), "too_many_pixels"),
        (b"a" * (10 * 1024 * 1024 + 1), "file_too_big"),
    ],
    ids=["exe", "zip", "gif", "cut", "pdf", "bomb", "big"],
)
def test_other_files_are_refused(world: World, content: bytes, code: str) -> None:
    ticket = world.ticket(world.olena)
    answer = upload(world, ticket, "photo.png", content, "image/png")
    assert answer.status_code == 400
    assert answer.json()["fields"]["file"][0]["code"] == code
    assert not Attachment.objects.exists()


# --- Deadlines ---------------------------------------------------------------------------------


def test_deadlines_use_working_hours(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    time_machine.move_to(MONDAY_10 + timedelta(hours=7), tick=False)  # Monday 17:00
    ticket = world.ticket(world.olena, priority="high")  # 1 h to answer, 8 h to solve
    assert ticket.response_due == datetime(2026, 12, 21, 16, 0, tzinfo=UTC)  # Monday 18:00
    assert ticket.resolve_due == datetime(2026, 12, 22, 14, 0, tzinfo=UTC)  # Tuesday 16:00
    Holiday.objects.create(site=world.site, date="2026-12-22")
    holiday = world.ticket(world.olena, priority="high")
    assert holiday.resolve_due == datetime(2026, 12, 23, 14, 0, tzinfo=UTC)


def test_the_clock_stands_still_while_it_waits(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    time_machine.move_to(MONDAY_10, tick=False)
    ticket = world.ticket(world.olena, priority="high")  # due Monday 18:00
    due = ticket.resolve_due
    services.move(world.technician, ticket.pk, "in_progress")
    services.move(world.technician, ticket.pk, "waiting", "Which room?")

    time_machine.move_to(MONDAY_10 + timedelta(days=1), tick=False)  # a working day later
    waiting = Ticket.objects.get(pk=ticket.pk)
    assert not waiting.is_overdue(timezone.now())
    assert not Ticket.objects.overdue(timezone.now()).exists()

    services.comment(world.olena, ticket.pk, body="204")
    ticket.refresh_from_db()
    assert ticket.paused_for == timedelta(hours=9)
    assert ticket.resolve_due == due + timedelta(days=1)


def test_a_new_priority_moves_the_deadline(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    time_machine.move_to(MONDAY_10, tick=False)
    ticket = world.ticket(world.olena, priority="low")
    services.set_priority(world.technician, ticket.pk, "urgent")
    ticket.refresh_from_db()
    assert ticket.resolve_due == MONDAY_10 + timedelta(hours=4)
    time_machine.move_to(MONDAY_10 + timedelta(hours=4, minutes=1), tick=False)
    assert ticket.is_overdue(timezone.now())


def test_the_list_and_the_row_agree_on_overdue(world: World, time_machine) -> None:  # type: ignore[no-untyped-def]
    time_machine.move_to(MONDAY_10, tick=False)
    for priority in ("low", "normal", "high"):
        world.ticket(world.olena, priority=priority)
        answered = world.ticket(world.olena, priority=priority)
        services.move(world.technician, answered.pk, "in_progress")
        paused = world.ticket(world.olena, priority=priority)
        services.move(world.technician, paused.pk, "in_progress")
        services.move(world.technician, paused.pk, "waiting", "?")
        done = world.ticket(world.olena, priority=priority)
        services.move(world.technician, done.pk, "in_progress")
        services.move(world.technician, done.pk, "resolved")
    for hours in (0, 1, 3, 5, 9, 24, 48, 100, 500):
        now = MONDAY_10 + timedelta(hours=hours, seconds=1)
        by_query = set(Ticket.objects.overdue(now).values_list("pk", flat=True))
        by_row = {one.pk for one in Ticket.objects.all() if one.is_overdue(now)}
        assert by_query == by_row


def test_an_employee_cannot_find_out_which_ids_exist(world: World) -> None:
    foreign = world.give(world.taras).asset_id
    body = {"kind": "problem", "title": "x", "description": "y"}
    client = client_for(world.olena)
    for field, exists in (("asset", foreign), ("requester", world.taras.pk)):
        answers = [client.post("/api/tickets/", {**body, field: pk}) for pk in (exists, 999_999)]
        assert [one.status_code for one in answers] == [400, 400]
        real, invented = (one.json()["fields"][field][0] for one in answers)
        assert real["detail"].replace(str(exists), "?") == invented["detail"].replace("999999", "?")


def test_files_in_answers_count_too(world: World, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from kitroom.tickets.views import FilesThrottle

    monkeypatch.setattr(FilesThrottle, "rate", "2/hour", raising=False)
    url = f"/api/tickets/{world.ticket(world.olena).pk}/comments/"
    client = client_for(world.olena)

    def answer(**more: Any) -> int:
        return client.post(url, {"body": "x", **more}, format="multipart").status_code

    def file() -> SimpleUploadedFile:
        return SimpleUploadedFile("a.png", picture(), "image/png")

    assert [answer(files=[file()]) for _ in range(3)] == [201, 201, 429]
    assert answer() == 201  # words are free
