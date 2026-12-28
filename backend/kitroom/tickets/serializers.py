from typing import Any

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from kitroom.equipment.models import Asset, Category
from kitroom.people.models import User
from kitroom.people.serializers import PersonRefSerializer
from kitroom.tickets.models import (
    Attachment,
    Comment,
    Priority,
    SlaPolicy,
    Ticket,
    TicketEvent,
    TicketKind,
    TicketStatus,
)
from kitroom.tickets.services import next_steps


class AssetRefSerializer(serializers.ModelSerializer[Asset]):
    model_name = serializers.CharField(source="model.__str__", read_only=True)

    class Meta:
        model = Asset
        fields = ["id", "tag", "model_name"]


class TicketListSerializer(serializers.ModelSerializer[Ticket]):
    requester = PersonRefSerializer()
    assignee = PersonRefSerializer(allow_null=True)
    asset = AssetRefSerializer(allow_null=True)
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "id",
            "kind",
            "title",
            "priority",
            "status",
            "requester",
            "assignee",
            "asset",
            "created_at",
            "response_due",
            "resolve_due",
            "first_response_at",
            "resolved_at",
            "overdue",
        ]

    @extend_schema_field(serializers.BooleanField())
    def get_overdue(self, ticket: Ticket) -> bool:
        return ticket.is_overdue(timezone.now())


class AttachmentSerializer(serializers.ModelSerializer[Attachment]):
    uploaded_by = PersonRefSerializer()

    class Meta:
        model = Attachment
        fields = ["id", "name", "content_type", "size", "uploaded_by", "created_at"]


class CommentSerializer(serializers.ModelSerializer[Comment]):
    author = PersonRefSerializer()
    attachments = AttachmentSerializer(many=True)

    class Meta:
        model = Comment
        fields = ["id", "author", "body", "internal", "created_at", "attachments"]


class TicketEventSerializer(serializers.ModelSerializer[TicketEvent]):
    actor = PersonRefSerializer(allow_null=True)

    class Meta:
        model = TicketEvent
        fields = ["id", "kind", "actor", "before", "after", "note", "created_at"]


class TicketSerializer(TicketListSerializer):
    category = serializers.PrimaryKeyRelatedField[Category](read_only=True, allow_null=True)
    category_name = serializers.CharField(source="category.name", default=None, allow_null=True)
    comments = serializers.SerializerMethodField()
    attachments = serializers.SerializerMethodField()
    events = TicketEventSerializer(many=True)
    next_steps = serializers.SerializerMethodField()

    class Meta(TicketListSerializer.Meta):
        fields = [
            *TicketListSerializer.Meta.fields,
            "description",
            "category",
            "category_name",
            "closed_at",
            "comments",
            "attachments",
            "events",
            "next_steps",
        ]

    @property
    def _reader(self) -> User:
        # No default on purpose: a caller that forgets the reader gets an error, not the notes.
        reader = self.context["reader"]
        if not isinstance(reader, User):
            raise TypeError("A ticket is always shown to somebody.")
        return reader

    @extend_schema_field(CommentSerializer(many=True))
    def get_comments(self, ticket: Ticket) -> Any:
        rows = ticket.comments.select_related("author").prefetch_related("attachments__uploaded_by")
        if not self._reader.reads_everything:
            rows = rows.filter(internal=False)
        return CommentSerializer(rows, many=True).data

    @extend_schema_field(AttachmentSerializer(many=True))
    def get_attachments(self, ticket: Ticket) -> Any:
        rows = ticket.attachments.filter(comment=None).select_related("uploaded_by")
        return AttachmentSerializer(rows, many=True).data

    @extend_schema_field(serializers.ListField(child=serializers.ChoiceField(TicketStatus.choices)))
    def get_next_steps(self, ticket: Ticket) -> list[str]:
        return next_steps(ticket, self._reader)


class TicketCreateSerializer(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(choices=TicketKind.choices)
    title = serializers.CharField(max_length=160)
    description = serializers.CharField(max_length=5000)
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.NORMAL)
    asset = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.all(), required=False, allow_null=True
    )
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(), required=False, allow_null=True
    )
    requester = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=False,
        help_text="Only for IT: opens the ticket for somebody else.",
    )

    def get_fields(self) -> dict[str, serializers.Field[Any, Any, Any, Any]]:
        """For an employee, things and people of others are unknown ids like any other.

        The answer is then exactly the same, so nobody can find out which ids exist.
        """
        fields = super().get_fields()
        reader = self.context.get("reader")
        if isinstance(reader, User) and not reader.is_it:
            fields["asset"] = serializers.PrimaryKeyRelatedField(
                queryset=Asset.objects.filter(holder=reader), required=False, allow_null=True
            )
            fields["requester"] = serializers.PrimaryKeyRelatedField(
                queryset=User.objects.filter(pk=reader.pk), required=False
            )
        return fields


class TicketMoveSerializer(serializers.Serializer[Any]):
    status = serializers.ChoiceField(choices=TicketStatus.choices)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class TicketAssignSerializer(serializers.Serializer[Any]):
    assignee = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), allow_null=True)


class TicketPrioritySerializer(serializers.Serializer[Any]):
    priority = serializers.ChoiceField(choices=Priority.choices)


class CommentCreateSerializer(serializers.Serializer[Any]):
    body = serializers.CharField(max_length=5000)
    internal = serializers.BooleanField(default=False)
    files = serializers.ListField(
        child=serializers.FileField(), required=False, max_length=settings.FILES_PER_REQUEST
    )


class TicketFilesSerializer(serializers.Serializer[Any]):
    files = serializers.ListField(
        child=serializers.FileField(), allow_empty=False, max_length=settings.FILES_PER_REQUEST
    )


class SlaPolicySerializer(serializers.ModelSerializer[SlaPolicy]):
    priority = serializers.ChoiceField(choices=Priority.choices, read_only=True)
    response_minutes = serializers.IntegerField(min_value=1, max_value=60 * 24 * 60)
    resolve_minutes = serializers.IntegerField(min_value=1, max_value=60 * 24 * 60)

    class Meta:
        model = SlaPolicy
        fields = ["priority", "response_minutes", "resolve_minutes"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["resolve_minutes"] < attrs["response_minutes"]:
            raise serializers.ValidationError(
                {"resolve_minutes": "Solving cannot be promised sooner than an answer."},
                code="sooner_than_response",
            )
        return attrs
