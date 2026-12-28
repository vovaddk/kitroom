from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from kitroom.equipment.models import (
    TAG_PATTERN,
    Asset,
    AssetModel,
    Assignment,
    Category,
    ImportBatch,
    Location,
    Movement,
    ReturnCondition,
)
from kitroom.people.models import User
from kitroom.people.serializers import PersonRefSerializer
from kitroom.tickets.models import Ticket


class CategorySerializer(serializers.ModelSerializer[Category]):
    class Meta:
        model = Category
        fields = ["id", "name"]


class AssetModelSerializer(serializers.ModelSerializer[AssetModel]):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = AssetModel
        fields = ["id", "category", "category_name", "manufacturer", "name"]


class LocationSerializer(serializers.ModelSerializer[Location]):
    site_name = serializers.CharField(source="site.name", read_only=True)

    class Meta:
        model = Location
        fields = ["id", "site", "site_name", "name"]


class AssetBriefSerializer(serializers.ModelSerializer[Asset]):
    """What the person who has the thing may know about it. No notes of the IT team."""

    model_name = serializers.CharField(source="model.__str__", read_only=True)
    category_name = serializers.CharField(source="model.category.name", read_only=True)

    class Meta:
        model = Asset
        fields = ["id", "tag", "serial", "model_name", "category_name", "warranty_until", "state"]


class AssetListSerializer(AssetBriefSerializer):
    holder = PersonRefSerializer(allow_null=True)
    location = LocationSerializer()

    class Meta(AssetBriefSerializer.Meta):
        fields = [*AssetBriefSerializer.Meta.fields, "holder", "location"]


class AssignmentRefSerializer(serializers.ModelSerializer[Assignment]):
    holder = PersonRefSerializer()

    class Meta:
        model = Assignment
        fields = ["id", "status", "holder", "holder_returned_at", "received_at"]


class AssetSerializer(AssetListSerializer):
    model = AssetModelSerializer()
    assignment = serializers.SerializerMethodField()
    open_tickets = serializers.SerializerMethodField()

    class Meta(AssetListSerializer.Meta):
        fields = [
            *AssetListSerializer.Meta.fields,
            "model",
            "purchased_on",
            "notes",
            "created_at",
            "assignment",
            "open_tickets",
        ]

    @extend_schema_field(AssignmentRefSerializer(allow_null=True))
    def get_assignment(self, asset: Asset) -> Any:
        found = asset.assignments.open().select_related("holder").first()
        return AssignmentRefSerializer(found).data if found else None

    @extend_schema_field(serializers.IntegerField())
    def get_open_tickets(self, asset: Asset) -> int:
        return Ticket.objects.open().filter(asset=asset).count()


class AssetWriteSerializer(serializers.Serializer[Any]):
    tag = serializers.RegexField(TAG_PATTERN, max_length=40)
    serial = serializers.CharField(max_length=80, required=False, allow_blank=True)
    model = serializers.PrimaryKeyRelatedField(queryset=AssetModel.objects.all())
    purchased_on = serializers.DateField(required=False, allow_null=True)
    warranty_until = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        old = self.instance
        bought = attrs.get("purchased_on", getattr(old, "purchased_on", None))
        ends = attrs.get("warranty_until", getattr(old, "warranty_until", None))
        if bought and ends and ends < bought:
            raise serializers.ValidationError(
                {"warranty_until": "The warranty ends before the purchase."},
                code="before_purchase",
            )
        return attrs


class AssetCreateSerializer(AssetWriteSerializer):
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.all())


class MovementSerializer(serializers.ModelSerializer[Movement]):
    actor = PersonRefSerializer(allow_null=True)
    from_holder = PersonRefSerializer(allow_null=True)
    to_holder = PersonRefSerializer(allow_null=True)
    from_location = LocationSerializer()
    to_location = LocationSerializer()
    changes = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField(allow_blank=True)),
        help_text="Only for corrections: the old and the new value of each field.",
    )

    class Meta:
        model = Movement
        fields = [
            "id",
            "seq",
            "kind",
            "from_state",
            "to_state",
            "from_holder",
            "to_holder",
            "from_location",
            "to_location",
            "actor",
            "note",
            "changes",
            "created_at",
        ]


class DifferenceSerializer(serializers.Serializer[Any]):
    asset_id = serializers.IntegerField()
    tag = serializers.CharField()
    problem = serializers.ChoiceField(choices=["gap", "jump", "state", "assignment"])


class LedgerCheckSerializer(serializers.Serializer[Any]):
    ok = serializers.BooleanField()
    assets = serializers.IntegerField()
    movements = serializers.IntegerField()
    differences = DifferenceSerializer(many=True)


class NoteSerializer(serializers.Serializer[Any]):
    note = serializers.CharField(max_length=500)


class RelocateSerializer(serializers.Serializer[Any]):
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.all())
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class FoundSerializer(serializers.Serializer[Any]):
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.all(), required=False)
    note = serializers.CharField(max_length=500)


class LabelSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    tag = serializers.CharField()
    model_name = serializers.CharField()
    serial = serializers.CharField()
    url = serializers.CharField()
    qr = serializers.CharField(help_text="A data: address of an SVG picture.")


class AssignmentSerializer(serializers.ModelSerializer[Assignment]):
    """The paper of one hand-over. The holder reads the same paper as the IT team."""

    asset = AssetBriefSerializer()
    holder = PersonRefSerializer()
    issued_by = PersonRefSerializer()
    received_by = PersonRefSerializer(allow_null=True)

    class Meta:
        model = Assignment
        fields = [
            "id",
            "asset",
            "holder",
            "status",
            "ticket",
            "issued_by",
            "issued_at",
            "issue_note",
            "confirmed_at",
            "holder_returned_at",
            "received_at",
            "received_by",
            "condition",
            "return_note",
            "unsigned_reason",
            "closed_at",
            "close_note",
        ]


class IssuedSerializer(serializers.Serializer[Any]):
    """One hand-over for each thing."""

    created = AssignmentSerializer(many=True)


class IssueSerializer(serializers.Serializer[Any]):
    holder = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    assets = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False, max_length=30
    )
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    ticket = serializers.PrimaryKeyRelatedField(
        queryset=Ticket.objects.all(), required=False, allow_null=True
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        ticket = attrs.get("ticket")
        if ticket is not None and ticket.requester_id != attrs["holder"].pk:
            raise serializers.ValidationError(
                {"ticket": "The ticket belongs to somebody else."}, code="other_person"
            )
        return attrs


class ReceiveSerializer(serializers.Serializer[Any]):
    condition = serializers.ChoiceField(choices=ReturnCondition.choices)
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.all())
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["condition"] == ReturnCondition.DAMAGED and not attrs.get("note"):
            raise serializers.ValidationError({"note": "Describe the damage."}, code="required")
        return attrs


class ConfirmSerializer(serializers.Serializer[Any]):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False, max_length=30
    )


class OptionalNoteSerializer(serializers.Serializer[Any]):
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class OptionalReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)


class ImportErrorSerializer(serializers.Serializer[Any]):
    column = serializers.CharField(allow_blank=True)
    code = serializers.CharField()
    other_line = serializers.IntegerField(required=False)
    limit = serializers.IntegerField(required=False)
    expected = serializers.CharField(required=False)


class ImportRowSerializer(serializers.Serializer[Any]):
    line = serializers.IntegerField()
    values = serializers.DictField(child=serializers.CharField(allow_blank=True))
    errors = ImportErrorSerializer(many=True)  # type: ignore[assignment]


class ImportSerializer(serializers.ModelSerializer[ImportBatch]):
    rows = ImportRowSerializer(many=True)
    good_count = serializers.SerializerMethodField()
    bad_count = serializers.SerializerMethodField()

    class Meta:
        model = ImportBatch
        fields = [
            "id",
            "filename",
            "status",
            "created_at",
            "applied_at",
            "created_count",
            "good_count",
            "bad_count",
            "rows",
        ]

    @extend_schema_field(serializers.IntegerField())
    def get_good_count(self, batch: ImportBatch) -> int:
        return sum(1 for row in batch.rows if not row["errors"])

    @extend_schema_field(serializers.IntegerField())
    def get_bad_count(self, batch: ImportBatch) -> int:
        return sum(1 for row in batch.rows if row["errors"])


class ImportUploadSerializer(serializers.Serializer[Any]):
    file = serializers.FileField()


class ImportApplySerializer(serializers.Serializer[Any]):
    skip_invalid = serializers.BooleanField(default=False)
