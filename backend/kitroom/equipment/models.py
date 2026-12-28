from __future__ import annotations

from functools import reduce
from operator import or_

from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower, Upper

from kitroom.core.clock import now
from kitroom.people.models import Site, User


class Category(models.Model):
    name = models.CharField(max_length=60)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"
        constraints = [models.UniqueConstraint(Lower("name"), name="category_name_unique")]

    def __str__(self) -> str:
        return self.name


class AssetModel(models.Model):
    """What a thing is: "Dell Latitude 5450". One row for all pieces of the same kind."""

    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="models")
    manufacturer = models.CharField(max_length=60)
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["manufacturer", "name"]
        constraints = [
            models.UniqueConstraint(Lower("manufacturer"), Lower("name"), name="model_unique")
        ]

    def __str__(self) -> str:
        return f"{self.manufacturer} {self.name}"


class Location(models.Model):
    site = models.ForeignKey(Site, on_delete=models.PROTECT, related_name="locations")
    name = models.CharField(max_length=80)

    class Meta:
        ordering = ["site__name", "name"]
        constraints = [models.UniqueConstraint("site", Lower("name"), name="location_unique")]

    def __str__(self) -> str:
        return self.name


class AssetState(models.TextChoices):
    NEW = "new"  # Only before the first movement. Never visible after a commit.
    IN_STOCK = "in_stock"
    AWAITING = "awaiting"  # Offered to somebody who has not confirmed yet.
    ISSUED = "issued"
    RETURNING = "returning"  # One of the two sides has not signed the return yet.
    IN_REPAIR = "in_repair"
    LOST = "lost"
    RETIRED = "retired"


class MovementKind(models.TextChoices):
    REGISTERED = "registered"
    OFFERED = "offered"
    CONFIRMED = "confirmed"
    DECLINED = "declined"
    OFFER_CANCELLED = "offer_cancelled"
    RETURN_STARTED = "return_started"
    RETURN_STOPPED = "return_stopped"
    RETURNED = "returned"
    RELOCATED = "relocated"
    CORRECTED = "corrected"  # What the thing is, not where it is: number, model, warranty.
    REPAIR_STARTED = "repair_started"
    REPAIR_FINISHED = "repair_finished"
    LOST = "lost"
    FOUND = "found"
    RETIRED = "retired"


# Every allowed step. The database checks the same list, see `movement_step_allowed`.
STEPS: dict[MovementKind, set[tuple[AssetState, AssetState]]] = {
    MovementKind.REGISTERED: {(AssetState.NEW, AssetState.IN_STOCK)},
    MovementKind.OFFERED: {(AssetState.IN_STOCK, AssetState.AWAITING)},
    MovementKind.CONFIRMED: {(AssetState.AWAITING, AssetState.ISSUED)},
    MovementKind.DECLINED: {(AssetState.AWAITING, AssetState.IN_STOCK)},
    MovementKind.OFFER_CANCELLED: {(AssetState.AWAITING, AssetState.IN_STOCK)},
    MovementKind.RETURN_STARTED: {(AssetState.ISSUED, AssetState.RETURNING)},
    MovementKind.RETURN_STOPPED: {(AssetState.RETURNING, AssetState.ISSUED)},
    MovementKind.RETURNED: {
        (AssetState.RETURNING, AssetState.IN_STOCK),
        # The holder cannot sign any more, or a manager closes the return without them.
        (AssetState.ISSUED, AssetState.IN_STOCK),
    },
    MovementKind.RELOCATED: {
        (AssetState.IN_STOCK, AssetState.IN_STOCK),
        (AssetState.ISSUED, AssetState.ISSUED),
        (AssetState.IN_REPAIR, AssetState.IN_REPAIR),
    },
    MovementKind.CORRECTED: {(state, state) for state in AssetState if state != AssetState.NEW},
    MovementKind.REPAIR_STARTED: {(AssetState.IN_STOCK, AssetState.IN_REPAIR)},
    MovementKind.REPAIR_FINISHED: {(AssetState.IN_REPAIR, AssetState.IN_STOCK)},
    MovementKind.LOST: {
        (AssetState.IN_STOCK, AssetState.LOST),
        (AssetState.IN_REPAIR, AssetState.LOST),
        (AssetState.ISSUED, AssetState.LOST),
        (AssetState.RETURNING, AssetState.LOST),
    },
    MovementKind.FOUND: {(AssetState.LOST, AssetState.IN_STOCK)},
    MovementKind.RETIRED: {
        (AssetState.IN_STOCK, AssetState.RETIRED),
        (AssetState.IN_REPAIR, AssetState.RETIRED),
        (AssetState.LOST, AssetState.RETIRED),
    },
}

HELD = [AssetState.ISSUED, AssetState.RETURNING]

# A number is printed on labels and is a part of web addresses.
TAG_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]*$"


class Asset(models.Model):
    """One piece of equipment.

    `state`, `holder`, `location` and `last_seq` are a copy of the last movement. A database
    trigger writes them when a movement is added and refuses every other change to them.
    """

    tag = models.CharField(max_length=40)
    serial = models.CharField(max_length=80, blank=True)
    model = models.ForeignKey(AssetModel, on_delete=models.PROTECT, related_name="assets")
    purchased_on = models.DateField(null=True, blank=True)
    warranty_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, max_length=2000)
    created_at = models.DateTimeField(default=now)

    state = models.CharField(max_length=12, choices=AssetState, default=AssetState.NEW)
    holder = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True, related_name="equipment"
    )
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="assets")
    last_seq = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["tag"]
        constraints = [
            models.UniqueConstraint(Upper("tag"), name="asset_tag_unique"),
            models.UniqueConstraint(
                Upper("serial"), condition=~Q(serial=""), name="asset_serial_unique"
            ),
            models.CheckConstraint(
                condition=Q(state__in=HELD, holder__isnull=False)
                | (~Q(state__in=HELD) & Q(holder__isnull=True)),
                name="asset_holder_matches_state",
            ),
        ]
        indexes = [
            models.Index(fields=["tag"], name="asset_by_tag"),
            models.Index(fields=["state", "tag"], name="asset_by_state"),
            models.Index(fields=["warranty_until"], name="asset_by_warranty"),
            GinIndex(OpClass(Upper("tag"), name="gin_trgm_ops"), name="asset_tag_search"),
            GinIndex(OpClass(Upper("serial"), name="gin_trgm_ops"), name="asset_serial_search"),
        ]

    def __str__(self) -> str:
        return self.tag


class AssignmentStatus(models.TextChoices):
    PENDING = "pending"  # Handed over by IT, not confirmed by the person yet.
    ACTIVE = "active"
    RETURNING = "returning"
    RETURNED = "returned"
    DECLINED = "declined"
    CANCELLED = "cancelled"
    LOST = "lost"


OPEN_ASSIGNMENT = [
    AssignmentStatus.PENDING,
    AssignmentStatus.ACTIVE,
    AssignmentStatus.RETURNING,
]


class ReturnCondition(models.TextChoices):
    GOOD = "good"
    DAMAGED = "damaged"


class AssignmentQuerySet(models.QuerySet["Assignment"]):
    def open(self) -> AssignmentQuerySet:
        return self.filter(status__in=OPEN_ASSIGNMENT)

    def visible_to(self, user: User) -> AssignmentQuerySet:
        return self if user.reads_everything else self.filter(holder=user)


class Assignment(models.Model):
    """One thing, one person, from the hand-over to the return.

    Both ends need two signatures: of the person and of somebody from IT.
    """

    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="assignments")
    holder = models.ForeignKey(User, on_delete=models.PROTECT, related_name="assignments")
    status = models.CharField(
        max_length=10, choices=AssignmentStatus, default=AssignmentStatus.PENDING
    )
    ticket = models.ForeignKey(
        "tickets.Ticket", on_delete=models.PROTECT, null=True, blank=True, related_name="handovers"
    )

    issued_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    issued_at = models.DateTimeField(default=now)
    issue_note = models.CharField(max_length=500, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    # Return: the two signatures. Whichever comes second completes it.
    holder_returned_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    received_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    condition = models.CharField(max_length=10, choices=ReturnCondition, blank=True)
    return_location = models.ForeignKey(
        Location, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    return_note = models.CharField(max_length=500, blank=True)
    # Why the return was closed without the person's signature.
    unsigned_reason = models.CharField(max_length=500, blank=True)

    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    close_note = models.CharField(max_length=500, blank=True)

    objects = AssignmentQuerySet.as_manager()

    class Meta:
        ordering = ["-issued_at", "-id"]
        constraints = [
            # The heart of the project: a thing cannot be with two people. This holds for any
            # code, any script and any psql session.
            models.UniqueConstraint(
                fields=["asset"],
                condition=Q(status__in=OPEN_ASSIGNMENT),
                name="one_open_assignment_per_asset",
            ),
            models.CheckConstraint(
                condition=~Q(holder=F("issued_by")), name="assignment_not_to_yourself"
            ),
            models.CheckConstraint(
                condition=Q(received_by__isnull=True) | ~Q(holder=F("received_by")),
                name="assignment_not_received_from_yourself",
            ),
            models.CheckConstraint(
                condition=Q(status__in=OPEN_ASSIGNMENT, closed_at__isnull=True)
                | (~Q(status__in=OPEN_ASSIGNMENT) & Q(closed_at__isnull=False)),
                name="assignment_closed_at_matches",
            ),
            models.CheckConstraint(
                condition=~Q(status__in=["active", "returning", "returned"])
                | Q(confirmed_at__isnull=False),
                name="assignment_active_is_confirmed",
            ),
            models.CheckConstraint(
                condition=~Q(status="returning")
                | Q(holder_returned_at__isnull=False)
                | Q(received_at__isnull=False),
                name="assignment_returning_has_signature",
            ),
            models.CheckConstraint(
                condition=~Q(status="returned")
                | (
                    Q(received_at__isnull=False, received_by__isnull=False)
                    & ~Q(condition="")
                    & (Q(holder_returned_at__isnull=False) | ~Q(unsigned_reason=""))
                ),
                name="assignment_returned_is_signed",
            ),
        ]
        indexes = [
            models.Index(fields=["holder", "-issued_at"], name="assignment_by_holder"),
            models.Index(fields=["-issued_at", "-id"], name="assignment_by_date"),
            models.Index(
                fields=["status", "-issued_at"],
                name="assignment_waiting",
                condition=Q(status__in=["pending", "returning"]),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.asset_id} -> {self.holder_id}"


def _allowed_steps() -> Q:
    return reduce(
        or_,
        (
            Q(kind=kind.value, from_state=before.value, to_state=after.value)
            for kind, pairs in STEPS.items()
            for before, after in sorted(pairs)
        ),
    )


class Movement(models.Model):
    """The history of a thing. Rows are only added; the database refuses to change them."""

    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="movements")
    seq = models.PositiveIntegerField()
    kind = models.CharField(max_length=20, choices=MovementKind)
    from_state = models.CharField(max_length=12, choices=AssetState)
    to_state = models.CharField(max_length=12, choices=AssetState)
    from_holder = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="+")
    to_holder = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="+")
    from_location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="+")
    to_location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="+")
    assignment = models.ForeignKey(
        Assignment, on_delete=models.PROTECT, null=True, related_name="movements"
    )
    actor = models.ForeignKey(User, on_delete=models.PROTECT, null=True, related_name="+")
    note = models.CharField(max_length=500, blank=True)
    # Only for corrections: {"tag": ["KR-0001", "KR-0002"]}, old and new value of each field.
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=now)

    class Meta:
        ordering = ["asset", "-seq"]
        constraints = [
            models.UniqueConstraint(fields=["asset", "seq"], name="movement_seq_unique"),
            models.CheckConstraint(condition=_allowed_steps(), name="movement_step_allowed"),
            models.CheckConstraint(
                # A held thing goes to somebody else only through a return and a new hand-over.
                condition=~Q(from_state__in=HELD, to_state__in=HELD)
                | Q(from_holder=F("to_holder")),
                name="movement_keeps_the_holder",
            ),
        ]
        indexes = [models.Index(fields=["-created_at"], name="movement_by_date")]

    def __str__(self) -> str:
        return f"{self.asset_id}#{self.seq} {self.kind}"


class ImportStatus(models.TextChoices):
    PREVIEW = "preview"
    APPLIED = "applied"


class ImportBatch(models.Model):
    """A CSV file that was read and checked but changes nothing until it is applied."""

    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(default=now)
    filename = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=ImportStatus, default=ImportStatus.PREVIEW)
    # [{"line": 2, "values": {...}, "errors": [{"column", "code", "other_line"?}]}]
    rows = models.JSONField(default=list)
    applied_at = models.DateTimeField(null=True, blank=True)
    created_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-id"]
        verbose_name_plural = "import batches"

    def __str__(self) -> str:
        return self.filename
