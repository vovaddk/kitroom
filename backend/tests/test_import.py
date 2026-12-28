from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from kitroom.core.errors import DomainError
from kitroom.equipment import importing, ledger
from kitroom.equipment.models import Asset, AssetModel, Category
from tests.conftest import World, client_for

HEADER = "tag,serial,category,manufacturer,model,site,location,purchased_on,warranty_until,notes"
GOOD = "A-1,S1,Laptop,Dell,Latitude 5450,Kyiv,Storeroom,2026-01-10,2029-01-10,"


def send(world: World, text: str | bytes) -> Any:
    raw = text if isinstance(text, bytes) else text.encode()
    return client_for(world.technician).post(
        "/api/imports/", {"file": SimpleUploadedFile("kit.csv", raw)}, format="multipart"
    )


def problems(body: dict[str, Any]) -> dict[int, set[tuple[str, str]]]:
    return {
        row["line"]: {(error["column"], error["code"]) for error in row["errors"]}
        for row in body["rows"]
        if row["errors"]
    }


def test_the_preview_changes_nothing_and_apply_creates(world: World) -> None:
    text = f"{HEADER}\n{GOOD}\nA-2,,laptop,HP,EliteBook 840,kyiv,storeroom,10.01.2026,,New\n"
    batch = send(world, text).json()
    assert (batch["good_count"], batch["bad_count"]) == (2, 0)
    assert not Asset.objects.exists()

    url = f"/api/imports/{batch['id']}/apply/"
    done = client_for(world.technician).post(url, {}).json()
    assert (done["status"], done["created_count"]) == ("applied", 2)
    second = Asset.objects.get(tag="A-2")
    assert str(second.purchased_on) == "2026-01-10"
    assert second.state == "in_stock"
    assert AssetModel.objects.filter(manufacturer="HP").count() == 1
    assert not ledger.differences()
    again = client_for(world.technician).post(url, {})
    assert again.json()["code"] == "already_applied"
    foreign = client_for(world.second_technician).get(f"/api/imports/{batch['id']}/")
    assert foreign.status_code == 404


def test_every_bad_row_is_named_by_its_line_in_the_file(world: World) -> None:
    world.asset(tag="OLD-1", serial="OLDSERIAL")
    Category.objects.create(name="Monitor")
    lines = [
        HEADER,  # 1
        GOOD,  # 2
        '"B-1",S2,Laptop,Dell,X,Kyiv,Storeroom,,,"two',  # 3
        'lines of notes"',  # 4, the same row
        "",  # 5, skipped
        "a-1,S3,Laptop,Dell,X,Kyiv,Storeroom,,,",  # 6: tag of line 2
        "old-1,oldserial,Laptop,Dell,X,Kyiv,Storeroom,,,",  # 7
        ",S4,Laptop,Dell,,Kyiv,Storeroom,,,",  # 8
        "C-1,S5,Spaceship,Dell,X,Mars,Storeroom,,,",  # 9
        "C-2,S6,Laptop,Dell,X,Kyiv,Attic,,,",  # 10
        "C-3,S7,Laptop,Dell,X,Kyiv,Storeroom,31.02.2026,soon,",  # 11
        "C-4,S8,Laptop,Dell,X,Kyiv,Storeroom,2026-05-01,2026-04-01,",  # 12
        "C-5,S9,Laptop",  # 13
        f"{'T' * 41},,Laptop,Dell,X,Kyiv,Storeroom,,,",  # 14
        "A/B 1?,,Laptop,Dell,X,Kyiv,Storeroom,,,",  # 15: it would break the address of the label
        "C-6,,Monitor,dell,latitude 5450,Kyiv,Storeroom,,,",  # 16: this model is a laptop
    ]
    for ending in ("\n", "\r\n"):
        body = send(world, ending.join(lines)).json()
        assert problems(body) == {
            6: {("tag", "duplicate_in_file")},
            7: {("tag", "already_exists"), ("serial", "already_exists")},
            8: {("tag", "required"), ("model", "required")},
            9: {("category", "unknown"), ("site", "unknown")},
            10: {("location", "unknown")},
            11: {("purchased_on", "bad_date"), ("warranty_until", "bad_date")},
            12: {("warranty_until", "before_purchase")},
            13: {
                ("", "wrong_cell_count"),
                ("manufacturer", "required"),
                ("model", "required"),
                ("site", "required"),
                ("location", "required"),
            },
            14: {("tag", "too_long")},
            15: {("tag", "bad_tag")},
            16: {("category", "other_category")},
        }
        assert body["good_count"] == 2
    duplicate = next(row for row in body["rows"] if row["line"] == 6)
    assert duplicate["errors"][0]["other_line"] == 2

    url = f"/api/imports/{body['id']}/apply/"
    client = client_for(world.technician)
    refused = client.post(url, {})
    assert refused.json()["code"] == "has_bad_rows"
    assert refused.json()["meta"]["lines"] == list(range(6, 17))
    assert client.post(url, {"skip_invalid": True}).json()["created_count"] == 2


def test_files_from_excel_on_a_ukrainian_windows(world: World) -> None:
    text = f"{HEADER}\n{GOOD}Запасний".replace(",", ";")
    batch = send(world, text.encode("cp1251")).json()
    assert batch["rows"][0]["values"]["notes"] == "Запасний"
    batch = send(world, b"\xef\xbb\xbf" + text.encode()).json()
    assert batch["rows"][0]["values"]["tag"] == "A-1"


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b"tag,name\nA,B\n", "bad_header"),
        (HEADER.encode(), "no_rows"),
        (b"PK\x03\x04\x00\x00", "not_csv"),
        (f'{HEADER}\n{GOOD}\nX,"open'.encode(), "broken_quotes"),
        (b"x" * (2 * 1024 * 1024 + 1), "file_too_big"),
        (f"{HEADER}\n{(GOOD + chr(10)) * 5001}".encode(), "too_many_rows"),
    ],
    ids=["header", "empty", "zip", "quotes", "big", "rows"],
)
def test_files_that_cannot_be_read(world: World, raw: bytes, code: str) -> None:
    answer = send(world, raw)
    assert (answer.status_code, answer.json()["code"]) == (400, code)
    if code == "broken_quotes":
        assert answer.json()["meta"]["line"] == 3


def test_the_list_may_change_between_preview_and_apply(world: World) -> None:
    batch = importing.preview(world.technician, "a.csv", f"{HEADER}\n{GOOD}\n".encode())
    world.asset(tag="A-1")
    with pytest.raises(DomainError) as error:
        importing.apply(world.technician, batch.pk, skip_invalid=False)
    assert error.value.meta == {"lines": [2]}


def test_an_export_cannot_carry_formulas(world: World) -> None:
    world.asset(tag="A-1", notes="=HYPERLINK(1)")
    answer = client_for(world.technician).get("/api/assets/export.csv/")
    assert "'=HYPERLINK(1)" in answer.content.decode("utf-8-sig")


def test_a_preview_belongs_to_the_person_who_made_it(world: World) -> None:
    batch = send(world, f"{HEADER}\n{GOOD}").json()["id"]
    other = client_for(world.second_technician)
    assert other.get(f"/api/imports/{batch}/").status_code == 404
    assert other.post(f"/api/imports/{batch}/apply/", {}).status_code == 404
