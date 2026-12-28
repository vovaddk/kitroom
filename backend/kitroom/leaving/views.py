from typing import Any

import django_filters
from django.db.models import Count, IntegerField, OuterRef, QuerySet, Subquery
from django.db.models.functions import Coalesce
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import mixins, serializers, status
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from kitroom.core.access import IT, IT_AND_AUDIT, MANAGER, browser, current
from kitroom.equipment.models import Assignment
from kitroom.equipment.serializers import AssignmentSerializer
from kitroom.leaving import services
from kitroom.leaving.models import Offboarding, OffboardingStatus
from kitroom.people.models import User
from kitroom.people.serializers import PersonRefSerializer
from kitroom.tickets.models import Ticket
from kitroom.tickets.serializers import TicketListSerializer


class LeaverSerializer(serializers.ModelSerializer[User]):
    class Meta:
        model = User
        fields = ["id", "full_name", "job_title", "department", "is_active"]


class OffboardingListSerializer(serializers.ModelSerializer[Offboarding]):
    person = LeaverSerializer()
    missing = serializers.IntegerField(read_only=True)

    class Meta:
        model = Offboarding
        fields = ["id", "person", "last_day", "status", "missing", "opened_at", "closed_at"]


class OffboardingSerializer(OffboardingListSerializer):
    opened_by = PersonRefSerializer()
    closed_by = PersonRefSerializer(allow_null=True)
    items = serializers.SerializerMethodField()
    open_tickets = serializers.SerializerMethodField()

    class Meta(OffboardingListSerializer.Meta):
        fields = [
            *OffboardingListSerializer.Meta.fields,
            "note",
            "opened_by",
            "closed_by",
            "items",
            "open_tickets",
        ]

    @extend_schema_field(AssignmentSerializer(many=True))
    def get_items(self, offboarding: Offboarding) -> Any:
        rows = services.papers_of(offboarding).select_related(
            "asset__model__category", "holder", "issued_by", "received_by"
        )
        # What is still missing comes first.
        ordered = sorted(rows, key=lambda row: (row.closed_at is not None, row.asset.tag))
        return AssignmentSerializer(ordered, many=True).data

    @extend_schema_field(TicketListSerializer(many=True))
    def get_open_tickets(self, offboarding: Offboarding) -> Any:
        rows = (
            Ticket.objects.open()
            .filter(requester=offboarding.person_id)
            .select_related("requester", "assignee", "asset__model")
        )
        return TicketListSerializer(rows, many=True).data


class OffboardingStartSerializer(serializers.Serializer[Any]):
    person = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    last_day = serializers.DateField()
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class OffboardingFilter(django_filters.FilterSet):
    status = django_filters.ChoiceFilter(choices=OffboardingStatus.choices)
    person = django_filters.NumberFilter(field_name="person_id")

    class Meta:
        model = Offboarding
        fields: list[str] = []


class OffboardingViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet[Offboarding]
):
    access = {
        "list": IT_AND_AUDIT,
        "retrieve": IT_AND_AUDIT,
        "create": browser(IT),
        "complete": browser(MANAGER),
        "cancel": browser(MANAGER),
    }
    serializer_class = OffboardingSerializer
    filterset_class = OffboardingFilter
    queryset = Offboarding.objects.none()

    def get_queryset(self) -> QuerySet[Offboarding]:
        missing = (
            Assignment.objects.open()
            .filter(holder=OuterRef("person"))
            .order_by()
            .values("holder")
            .annotate(n=Count("pk"))
            .values("n")
        )
        return (
            Offboarding.objects.select_related("person", "opened_by", "closed_by")
            .annotate(missing=Coalesce(Subquery(missing), 0, output_field=IntegerField()))
            .order_by("last_day", "id")
        )

    def get_serializer_class(self) -> Any:
        return OffboardingListSerializer if self.action == "list" else OffboardingSerializer

    def _one(self, pk: int, code: int = status.HTTP_200_OK) -> Response:
        return Response(OffboardingSerializer(self.get_queryset().get(pk=pk)).data, status=code)

    @extend_schema(request=OffboardingStartSerializer, responses={201: OffboardingSerializer})
    def create(self, request: Request) -> Response:
        form = OffboardingStartSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        row = services.start(
            current(request),
            person_id=data["person"].pk,
            last_day=data["last_day"],
            note=data.get("note", ""),
        )
        return self._one(row.pk, status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=OffboardingSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request: Request, pk: str) -> Response:
        return self._one(services.complete(current(request), self.get_object().pk).pk)

    @extend_schema(request=None, responses=OffboardingSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: str) -> Response:
        return self._one(services.cancel(current(request), self.get_object().pk).pk)
