from __future__ import annotations

from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper

from kitroom.core.clock import now
from kitroom.equipment.models import Asset, AssetState, Location
from kitroom.people.models import Site, User


class StocktakeStatus(models.TextChoices):
    COUNTING = "counting"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class Stocktake(models.Model):
    """One count of a place. After it is closed, the database keeps it as it is."""

    site = models.ForeignKey(Site, on_delete=models.PROTECT, related_name="stocktakes")
    # Empty means the whole site.
    location = models.ForeignKey(
        Location, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    include_issued = models.BooleanField(default=False)
    status = models.CharField(
        max_length=10, choices=StocktakeStatus, default=StocktakeStatus.COUNTING
    )
    note = models.CharField(max_length=500, blank=True)
    opened_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    opened_at = models.DateTimeField(default=now)
    closed_by = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="+")
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self) -> str:
        return f"Stocktake {self.pk}"


class StocktakeResult(models.TextChoices):
    PENDING = "pending"  # Expected, not scanned yet. Only while counting.
    FOUND = "found"
    MISSING = "missing"
    MOVED = "moved"  # Not scanned, but it was handed over or moved while we counted.
    UNEXPECTED = "unexpected"  # Scanned here, but the records say it is somewhere else.
    UNKNOWN = "unknown"  # The code belongs to nothing we know.


class StocktakeItem(models.Model):
    """One thing in a count, with what the records said at the moment the count began."""

    stocktake = models.ForeignKey(Stocktake, on_delete=models.PROTECT, related_name="items")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, null=True, related_name="+")
    code = models.CharField(max_length=200)
    expected = models.BooleanField()
    result = models.CharField(max_length=12, choices=StocktakeResult)
    recorded_state = models.CharField(max_length=12, choices=AssetState, blank=True)
    recorded_location = models.ForeignKey(
        Location, on_delete=models.PROTECT, null=True, related_name="+"
    )
    recorded_holder = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="+")
    recorded_seq = models.PositiveIntegerField(default=0)
    scanned_at = models.DateTimeField(null=True, blank=True)
    scanned_by = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="+")

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["stocktake", "asset"],
                condition=Q(asset__isnull=False),
                name="stocktake_asset_once",
            ),
            models.UniqueConstraint(
                "stocktake",
                Upper("code"),
                condition=Q(asset__isnull=True),
                name="stocktake_unknown_code_once",
            ),
        ]
        indexes = [models.Index(fields=["stocktake", "result", "code"], name="item_by_result")]

    def __str__(self) -> str:
        return f"{self.code}: {self.result}"
