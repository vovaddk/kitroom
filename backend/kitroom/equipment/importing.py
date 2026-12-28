"""Import of equipment from CSV: read, show what is wrong and where, then apply.

Line numbers are those of the file as a text editor shows them. A quoted cell may contain line
breaks, so the number of a row is not simply its position.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models.functions import Upper
from django.utils import timezone

from kitroom.core.errors import DomainError
from kitroom.equipment.models import (
    TAG_PATTERN,
    Asset,
    AssetModel,
    AssetState,
    Category,
    ImportBatch,
    ImportStatus,
    Location,
    Movement,
    MovementKind,
)
from kitroom.people.models import User
from kitroom.people.services import lock_actor

COLUMNS = [
    "tag",
    "serial",
    "category",
    "manufacturer",
    "model",
    "site",
    "location",
    "purchased_on",
    "warranty_until",
    "notes",
]
REQUIRED = ["tag", "category", "manufacturer", "model", "site", "location"]
LIMITS = {"tag": 40, "serial": 80, "manufacturer": 60, "model": 100, "notes": 2000}
DATE_FORMATS = ["%Y-%m-%d", "%d.%m.%Y"]

Row = dict[str, Any]


def _bad_file(code: str, detail: str, **meta: Any) -> DomainError:
    return DomainError(code, detail, status=400, meta=meta)


def decode(raw: bytes) -> str:
    """UTF-8 first; Excel on a Ukrainian Windows saves CSV in Windows-1251."""
    if b"\x00" in raw:
        raise _bad_file("not_csv", "This is not a CSV file.")
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise _bad_file("not_csv", "The text encoding of the file is not known.")


def _numbered(text: str) -> Iterator[tuple[int, list[str]]]:
    first = text.split("\n", 1)[0]
    delimiter = max(",;\t", key=first.count)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    start = 1
    while True:
        try:
            cells = next(reader)
        except StopIteration:
            return
        except csv.Error as error:
            raise _bad_file(
                "broken_quotes", "A quote is opened and not closed properly.", line=start
            ) from error
        yield start, cells
        start = reader.line_num + 1


def parse(raw: bytes) -> list[Row]:
    if len(raw) > settings.IMPORT_MAX_BYTES:
        raise _bad_file("file_too_big", "The file is too big.", limit=settings.IMPORT_MAX_BYTES)
    lines = _numbered(decode(raw))
    _, header = next(lines, (1, []))
    names = [cell.strip().lower() for cell in header]
    missing = [name for name in REQUIRED if name not in names]
    unknown = [name for name in names if name and name not in COLUMNS]
    if missing or unknown or len(set(names)) != len(names):
        raise _bad_file(
            "bad_header",
            "The first line must name the columns.",
            missing=missing,
            unknown=unknown,
            expected=COLUMNS,
        )
    rows: list[Row] = []
    for line, cells in lines:
        if not any(cell.strip() for cell in cells):
            continue
        if len(rows) >= settings.IMPORT_MAX_ROWS:
            raise _bad_file("too_many_rows", "Too many rows.", limit=settings.IMPORT_MAX_ROWS)
        padded = cells + [""] * (len(names) - len(cells))
        values = {name: padded[i].strip() for i, name in enumerate(names) if name}
        errors = []
        if len(cells) != len(names):
            errors.append({"column": "", "code": "wrong_cell_count"})
        rows.append({"line": line, "values": values, "errors": errors})
    if not rows:
        raise _bad_file("no_rows", "The file has no rows.")
    return rows


def _date(value: str) -> date | None:
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(value, pattern).date()  # noqa: DTZ007 - a date has no zone
        except ValueError:
            continue
    return None


def _existing(field: str, values: list[str]) -> set[str]:
    wanted = {value.upper() for value in values if value}
    return set(
        Asset.objects.annotate(key=Upper(field))
        .filter(key__in=wanted)
        .values_list("key", flat=True)
    )


def _categories_of_models() -> dict[tuple[str, str], str]:
    rows = AssetModel.objects.values_list("manufacturer", "name", "category__name")
    return {(maker.lower(), name.lower()): category.lower() for maker, name, category in rows}


def _wrong_category(
    values: dict[str, str], known: set[str], kinds: dict[tuple[str, str], str]
) -> list[Row]:
    category = values.get("category", "").lower()
    if not category:
        return []
    if category not in known:
        return [{"column": "category", "code": "unknown"}]
    if not values.get("manufacturer") or not values.get("model"):
        return []
    # A model has one category: the one it has already, or that of its first row in the file.
    kind = (values["manufacturer"].lower(), values["model"].lower())
    if kinds.setdefault(kind, category) == category:
        return []
    return [{"column": "category", "code": "other_category", "expected": kinds[kind]}]


def check(rows: list[Row]) -> list[Row]:
    """Fills `errors` of every row. All look-ups are done once for the whole file."""
    categories = {name.lower() for name in Category.objects.values_list("name", flat=True)}
    places = {
        (site.lower(), name.lower())
        for site, name in Location.objects.values_list("site__name", "name")
    }
    sites = {site for site, _ in places}
    taken = {
        field: _existing(field, [row["values"].get(field, "") for row in rows])
        for field in ("tag", "serial")
    }
    seen: dict[tuple[str, str], int] = {}
    kinds = _categories_of_models()

    for row in rows:
        values = row["values"]
        errors = [error for error in row["errors"] if error["code"] == "wrong_cell_count"]

        def add(column: str, code: str, errors: list[Row] = errors, **more: Any) -> None:
            errors.append({"column": column, "code": code, **more})

        for column in REQUIRED:
            if not values.get(column):
                add(column, "required")
        for column, limit in LIMITS.items():
            if len(values.get(column, "")) > limit:
                add(column, "too_long", limit=limit)
        if values.get("tag") and not re.fullmatch(TAG_PATTERN, values["tag"]):
            add("tag", "bad_tag")
        for column in ("tag", "serial"):
            key = values.get(column, "").upper()
            if not key:
                continue
            if (column, key) in seen:
                add(column, "duplicate_in_file", other_line=seen[column, key])
            else:
                seen[column, key] = row["line"]
            if key in taken[column]:
                add(column, "already_exists")
        errors += _wrong_category(values, categories, kinds)
        site, place = values.get("site", "").lower(), values.get("location", "").lower()
        if site and site not in sites:
            add("site", "unknown")
        elif site and place and (site, place) not in places:
            add("location", "unknown")
        dates = {}
        for column in ("purchased_on", "warranty_until"):
            if values.get(column):
                dates[column] = _date(values[column])
                if dates[column] is None:
                    add(column, "bad_date")
        bought, ends = dates.get("purchased_on"), dates.get("warranty_until")
        if bought and ends and ends < bought:
            add("warranty_until", "before_purchase")
        row["errors"] = errors
    return rows


def preview(actor: User, filename: str, raw: bytes) -> ImportBatch:
    return ImportBatch.objects.create(
        created_by=actor, filename=filename[-200:], rows=check(parse(raw))
    )


@transaction.atomic
def apply(actor: User, batch_id: int, *, skip_invalid: bool) -> ImportBatch:
    actor, _ = lock_actor(actor)
    batch = ImportBatch.objects.select_for_update().get(pk=batch_id)
    if batch.status != ImportStatus.PREVIEW:
        raise DomainError("already_applied", "This file is already imported.")
    # Things may have changed since the preview, so everything is checked again.
    batch.rows = check(batch.rows)
    good = [row for row in batch.rows if not row["errors"]]
    if len(good) != len(batch.rows) and not skip_invalid:
        bad = [row["line"] for row in batch.rows if row["errors"]]
        raise DomainError("has_bad_rows", "Some rows are not valid.", meta={"lines": bad[:100]})
    if not good:
        raise DomainError("no_good_rows", "There is nothing to import.")
    try:
        with transaction.atomic():
            _create(actor, good)
    except IntegrityError as error:
        # Somebody registered the same tag between the check above and this insert.
        raise DomainError("import_conflict", "The equipment list has just changed.") from error
    batch.status = ImportStatus.APPLIED
    batch.applied_at = timezone.now()
    batch.created_count = len(good)
    batch.save()
    return batch


def _create(actor: User, rows: list[Row]) -> None:
    categories = {category.name.lower(): category for category in Category.objects.all()}
    places = {
        (place.site.name.lower(), place.name.lower()): place
        for place in Location.objects.select_related("site")
    }
    models = {
        (model.manufacturer.lower(), model.name.lower()): model
        for model in AssetModel.objects.all()
    }
    for row in rows:
        values = row["values"]
        key = (values["manufacturer"].lower(), values["model"].lower())
        if key not in models:
            models[key] = AssetModel.objects.create(
                category=categories[values["category"].lower()],
                manufacturer=values["manufacturer"],
                name=values["model"],
            )
    assets = Asset.objects.bulk_create(
        [
            Asset(
                tag=values["tag"],
                serial=values.get("serial", ""),
                model=models[values["manufacturer"].lower(), values["model"].lower()],
                location=places[values["site"].lower(), values["location"].lower()],
                purchased_on=_date(values.get("purchased_on", "")),
                warranty_until=_date(values.get("warranty_until", "")),
                notes=values.get("notes", ""),
            )
            for values in (row["values"] for row in rows)
        ],
        batch_size=1000,
    )
    Movement.objects.bulk_create(
        [
            Movement(
                asset=asset,
                seq=1,
                kind=MovementKind.REGISTERED,
                from_state=AssetState.NEW,
                to_state=AssetState.IN_STOCK,
                from_location_id=asset.location_id,
                to_location_id=asset.location_id,
                actor=actor,
            )
            for asset in assets
        ],
        batch_size=1000,
    )
