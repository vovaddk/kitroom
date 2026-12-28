from __future__ import annotations

import re
from typing import Any

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from kitroom.core.errors import DomainError
from kitroom.equipment.models import Asset, AssetState
from kitroom.people.models import User
from kitroom.people.services import lock_actor
from kitroom.stocktakes.models import Stocktake, StocktakeItem, StocktakeResult, StocktakeStatus

R = StocktakeResult

ON_THE_SHELF = [AssetState.IN_STOCK, AssetState.AWAITING, AssetState.IN_REPAIR]


@transaction.atomic
def start(actor: User, data: dict[str, Any]) -> Stocktake:
    actor, _ = lock_actor(actor)
    location = data.get("location")
    if location is not None and location.site_id != data["site"].pk:
        raise DomainError("other_site", "This place belongs to another office.", status=400)
    stocktake = Stocktake.objects.create(opened_by=actor, **data)
    states = list(ON_THE_SHELF)
    if stocktake.include_issued:
        states += [AssetState.ISSUED, AssetState.RETURNING]
    assets = Asset.objects.filter(location__site=stocktake.site, state__in=states)
    if location is not None:
        assets = assets.filter(location=location)
    StocktakeItem.objects.bulk_create(
        [
            StocktakeItem(
                stocktake=stocktake,
                asset=asset,
                code=asset.tag,
                expected=True,
                result=R.PENDING,
                recorded_state=asset.state,
                recorded_location_id=asset.location_id,
                recorded_holder_id=asset.holder_id,
                recorded_seq=asset.last_seq,
            )
            for asset in assets.order_by("tag").iterator(chunk_size=2000)
        ],
        batch_size=2000,
    )
    return stocktake


def _lock(stocktake_id: int) -> Stocktake:
    stocktake = Stocktake.objects.select_for_update(no_key=True).get(pk=stocktake_id)
    if stocktake.status != StocktakeStatus.COUNTING:
        raise DomainError("stocktake_closed", "This count is already closed.")
    return stocktake


def read_code(raw: str) -> str:
    """A scanner gives the address from the label, a keyboard gives the tag itself."""
    code = raw.strip()
    found = re.search(r"/a/([^/?#\s]+)/?(?:[?#].*)?$", code)
    return (found.group(1) if found else code)[:200]


def find_asset(code: str) -> Asset | None:
    return (
        Asset.objects.filter(tag__iexact=code).first()
        or Asset.objects.exclude(serial="").filter(serial__iexact=code).first()
    )


@transaction.atomic
def scan(actor: User, stocktake_id: int, raw: str) -> tuple[StocktakeItem, bool]:
    """Marks one thing as seen. Scanning the same label twice changes nothing."""
    actor, _ = lock_actor(actor)
    stocktake = _lock(stocktake_id)
    code = read_code(raw)
    asset = find_asset(code)
    items = StocktakeItem.objects.filter(stocktake=stocktake)
    item = (
        items.filter(asset=asset).first()
        if asset is not None
        else items.filter(asset=None, code__iexact=code).first()
    )
    if item is not None and item.scanned_at is not None:
        return item, False
    if item is None:
        item = StocktakeItem(
            stocktake=stocktake,
            asset=asset,
            code=asset.tag if asset else code,
            expected=False,
            result=R.UNEXPECTED if asset else R.UNKNOWN,
            recorded_state=asset.state if asset else "",
            recorded_location_id=asset.location_id if asset else None,
            recorded_holder_id=asset.holder_id if asset else None,
            recorded_seq=asset.last_seq if asset else 0,
        )
    else:
        item.result = R.FOUND
    item.scanned_at = timezone.now()
    item.scanned_by = actor
    item.save()
    return item, True


@transaction.atomic
def close(actor: User, stocktake_id: int) -> Stocktake:
    """Ends the count and writes down what is missing."""
    actor, _ = lock_actor(actor)
    stocktake = _lock(stocktake_id)
    waiting = stocktake.items.filter(result=R.PENDING)
    # F() cannot follow a relation in update(), so the moved ones are found first.
    moved = waiting.filter(~Q(asset__last_seq=F("recorded_seq"))).values_list("pk", flat=True)
    StocktakeItem.objects.filter(pk__in=list(moved)).update(result=R.MOVED)
    waiting.update(result=R.MISSING)
    stocktake.status = StocktakeStatus.CLOSED
    stocktake.closed_by = actor
    stocktake.closed_at = timezone.now()
    stocktake.save()
    return stocktake


@transaction.atomic
def cancel(actor: User, stocktake_id: int) -> Stocktake:
    actor, _ = lock_actor(actor)
    stocktake = _lock(stocktake_id)
    stocktake.status = StocktakeStatus.CANCELLED
    stocktake.closed_by = actor
    stocktake.closed_at = timezone.now()
    stocktake.save()
    return stocktake
