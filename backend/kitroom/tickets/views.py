from typing import Any

import django_filters
from django.db.models import Q, QuerySet
from django.http import FileResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from kitroom.core.access import EVERYONE, IT, IT_AND_AUDIT, MANAGER, WORKERS, current
from kitroom.equipment.views import UploadThrottle
from kitroom.people.models import Role, User
from kitroom.people.serializers import PersonRefSerializer
from kitroom.tickets import services
from kitroom.tickets.models import (
    Attachment,
    Priority,
    SlaPolicy,
    Ticket,
    TicketKind,
    TicketStatus,
)
from kitroom.tickets.serializers import (
    CommentCreateSerializer,
    SlaPolicySerializer,
    TicketAssignSerializer,
    TicketCreateSerializer,
    TicketFilesSerializer,
    TicketListSerializer,
    TicketMoveSerializer,
    TicketPrioritySerializer,
    TicketSerializer,
)


class TicketFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search", label="Number or words of the title")
    status = django_filters.MultipleChoiceFilter(choices=TicketStatus.choices)
    priority = django_filters.MultipleChoiceFilter(choices=Priority.choices)
    kind = django_filters.ChoiceFilter(choices=TicketKind.choices)
    assignee = django_filters.NumberFilter(field_name="assignee_id")
    unassigned = django_filters.BooleanFilter(field_name="assignee", lookup_expr="isnull")
    requester = django_filters.NumberFilter(field_name="requester_id")
    asset = django_filters.NumberFilter(field_name="asset_id")
    open = django_filters.BooleanFilter(method="only_open", label="Not finished yet")
    overdue = django_filters.BooleanFilter(method="only_overdue", label="Past a deadline")
    ordering = django_filters.OrderingFilter(fields=[("id", "id"), ("resolve_due", "resolve_due")])

    class Meta:
        model = Ticket
        fields: list[str] = []

    def search(self, queryset: QuerySet[Ticket], name: str, value: str) -> QuerySet[Ticket]:
        number = value.strip().lstrip("#")
        if number.isdecimal() and len(number) < 19:
            return queryset.filter(Q(pk=int(number)) | Q(title__icontains=value))
        for word in value.split()[:5]:
            queryset = queryset.filter(title__icontains=word)
        return queryset

    def only_open(self, queryset: Any, name: str, value: bool) -> Any:
        return queryset.open() if value else queryset

    def only_overdue(self, queryset: Any, name: str, value: bool) -> Any:
        return queryset.overdue(timezone.now()) if value else queryset


class FilesThrottle(UploadThrottle):
    """Counts only requests that bring files: plain answers stay free."""

    def allow_request(self, request: Request, view: Any) -> bool:
        return not request.FILES or super().allow_request(request, view)


class TicketViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet[Ticket]):
    """Employees see only the tickets they opened. A foreign ticket does not exist for them."""

    access = {
        "list": EVERYONE,
        "retrieve": EVERYONE,
        "create": WORKERS,
        "move": WORKERS,
        "comment": WORKERS,
        "files": WORKERS,
        "assign": IT,
        "priority": IT,
        "assignees": IT_AND_AUDIT,
    }
    serializer_class = TicketSerializer
    filterset_class = TicketFilter
    queryset = Ticket.objects.none()

    def get_queryset(self) -> QuerySet[Ticket]:
        return (
            Ticket.objects.visible_to(current(self.request))
            .select_related("requester", "assignee", "asset__model", "category")
            .order_by("-id")
        )

    def get_serializer_class(self) -> Any:
        return TicketListSerializer if self.action == "list" else TicketSerializer

    def get_serializer_context(self) -> dict[str, Any]:
        return {**super().get_serializer_context(), "reader": self.request.user}

    def filter_queryset(self, queryset: QuerySet[Any]) -> QuerySet[Any]:
        return super().filter_queryset(queryset) if self.action == "list" else queryset

    def get_parsers(self) -> list[Any]:
        if getattr(self, "action_map", {}).get("post") in {"comment", "files"}:
            return [MultiPartParser()]
        return super().get_parsers()

    def get_throttles(self) -> list[Any]:
        return [FilesThrottle()] if self.action in {"files", "comment"} else []

    def _ticket(self, pk: int, code: int = status.HTTP_200_OK) -> Response:
        ticket = self.get_queryset().prefetch_related("events__actor").get(pk=pk)
        return Response(
            TicketSerializer(ticket, context={"reader": current(self.request)}).data, status=code
        )

    @extend_schema(request=TicketCreateSerializer, responses={201: TicketSerializer})
    def create(self, request: Request) -> Response:
        form = TicketCreateSerializer(data=request.data, context=self.get_serializer_context())
        form.is_valid(raise_exception=True)
        data = dict(form.validated_data)
        user = current(request)
        ticket = services.open_ticket(user, requester=data.pop("requester", user), data=data)
        return self._ticket(ticket.pk, status.HTTP_201_CREATED)

    @extend_schema(request=TicketMoveSerializer, responses=TicketSerializer)
    @action(detail=True, methods=["post"])
    def move(self, request: Request, pk: str) -> Response:
        ticket = self.get_object()
        form = TicketMoveSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.move(current(request), ticket.pk, **form.validated_data)
        return self._ticket(ticket.pk)

    @extend_schema(request=TicketAssignSerializer, responses=TicketSerializer)
    @action(detail=True, methods=["post"])
    def assign(self, request: Request, pk: str) -> Response:
        ticket = self.get_object()
        form = TicketAssignSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        assignee = form.validated_data["assignee"]
        services.assign(current(request), ticket.pk, assignee.pk if assignee else None)
        return self._ticket(ticket.pk)

    @extend_schema(request=TicketPrioritySerializer, responses=TicketSerializer)
    @action(detail=True, methods=["post"])
    def priority(self, request: Request, pk: str) -> Response:
        ticket = self.get_object()
        form = TicketPrioritySerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.set_priority(current(request), ticket.pk, form.validated_data["priority"])
        return self._ticket(ticket.pk)

    @extend_schema(
        request={"multipart/form-data": CommentCreateSerializer}, responses={201: TicketSerializer}
    )
    @action(detail=True, methods=["post"], url_path="comments")
    def comment(self, request: Request, pk: str) -> Response:
        ticket = self.get_object()
        form = CommentCreateSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.comment(
            current(request),
            ticket.pk,
            body=form.validated_data["body"],
            internal=form.validated_data["internal"],
            uploads=form.validated_data.get("files", []),
        )
        return self._ticket(ticket.pk, status.HTTP_201_CREATED)

    @extend_schema(
        request={"multipart/form-data": TicketFilesSerializer}, responses={201: TicketSerializer}
    )
    @action(detail=True, methods=["post"])
    def files(self, request: Request, pk: str) -> Response:
        ticket = self.get_object()
        form = TicketFilesSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.attach_to_ticket(current(request), ticket.pk, form.validated_data["files"])
        return self._ticket(ticket.pk, status.HTTP_201_CREATED)

    @extend_schema(responses=PersonRefSerializer(many=True), filters=False)
    @action(detail=False, methods=["get"], pagination_class=None)
    def assignees(self, request: Request) -> Response:
        people = User.objects.filter(is_active=True, role__in=[Role.TECHNICIAN, Role.MANAGER])
        return Response(PersonRefSerializer(people, many=True).data)


class AttachmentViewSet(GenericViewSet[Attachment]):
    access = {"retrieve": EVERYONE}
    queryset = Attachment.objects.none()

    def get_queryset(self) -> QuerySet[Attachment]:
        user = current(self.request)
        files = Attachment.objects.filter(ticket__in=Ticket.objects.visible_to(user))
        return files if user.reads_everything else files.exclude(comment__internal=True)

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def retrieve(self, request: Request, pk: str) -> FileResponse:
        attachment = self.get_object()
        response = FileResponse(
            attachment.file.open("rb"),
            # Pictures may be shown in the page; everything else is only downloaded.
            as_attachment=not attachment.content_type.startswith("image/"),
            filename=attachment.name,
            content_type=attachment.content_type,
        )
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


class SlaPolicyViewSet(mixins.ListModelMixin, mixins.UpdateModelMixin, GenericViewSet[SlaPolicy]):
    """New promises count for tickets opened or changed from now on."""

    access = {"list": EVERYONE, "update": MANAGER}
    http_method_names = ["get", "put"]
    serializer_class = SlaPolicySerializer
    pagination_class = None
    queryset = SlaPolicy.objects.all()
