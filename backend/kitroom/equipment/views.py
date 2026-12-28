import csv
import io
import re
from datetime import timedelta
from typing import Any

import django_filters
import segno
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.throttling import UserRateThrottle
from rest_framework.viewsets import GenericViewSet

from kitroom.core.access import EVERYONE, IT, IT_AND_AUDIT, MANAGER, WORKERS, current
from kitroom.core.csvout import csv_response
from kitroom.core.pagination import Pages
from kitroom.equipment import importing, ledger, services
from kitroom.equipment.models import (
    TAG_PATTERN,
    Asset,
    AssetModel,
    AssetState,
    Assignment,
    AssignmentStatus,
    Category,
    ImportBatch,
    Location,
    Movement,
)
from kitroom.equipment.serializers import (
    AssetCreateSerializer,
    AssetListSerializer,
    AssetModelSerializer,
    AssetSerializer,
    AssetWriteSerializer,
    AssignmentSerializer,
    CategorySerializer,
    ConfirmSerializer,
    FoundSerializer,
    ImportApplySerializer,
    ImportSerializer,
    ImportUploadSerializer,
    IssuedSerializer,
    IssueSerializer,
    LabelSerializer,
    LedgerCheckSerializer,
    LocationSerializer,
    MovementSerializer,
    NoteSerializer,
    OptionalNoteSerializer,
    OptionalReasonSerializer,
    ReceiveSerializer,
    RelocateSerializer,
)
from kitroom.people.models import User
from kitroom.people.serializers import ReasonSerializer

LABELS_PER_PAGE = 200
EXPORT_LIMIT = 100_000


class UploadThrottle(UserRateThrottle):
    scope = "upload"


class CreateUniqueName(mixins.CreateModelMixin):
    """Names are unique without regard to upper and lower case.

    DRF does not check such a rule itself, so the refusal of the database becomes a field error.
    """

    def perform_create(self, serializer: BaseSerializer[Any]) -> None:
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError as error:
            if not services.constraint_of(error).endswith("_unique"):
                raise
            raise ValidationError(
                {"name": [ErrorDetail("This name is already used.", code="unique")]}
            ) from error


class CategoryViewSet(mixins.ListModelMixin, CreateUniqueName, GenericViewSet[Category]):
    access = {"list": EVERYONE, "create": IT}
    serializer_class = CategorySerializer
    pagination_class = None
    queryset = Category.objects.all()


class AssetModelViewSet(mixins.ListModelMixin, CreateUniqueName, GenericViewSet[AssetModel]):
    access = {"list": IT_AND_AUDIT, "create": IT}
    serializer_class = AssetModelSerializer
    pagination_class = None
    queryset = AssetModel.objects.select_related("category")


class LocationViewSet(mixins.ListModelMixin, CreateUniqueName, GenericViewSet[Location]):
    access = {"list": IT_AND_AUDIT, "create": IT}
    serializer_class = LocationSerializer
    pagination_class = None
    queryset = Location.objects.select_related("site")


def search_assets(queryset: QuerySet[Asset], value: str) -> QuerySet[Asset]:
    """Every word must be in the tag, the serial number, the model or the holder's name.

    Models and people are few, so their ids are looked up first. PostgreSQL can then combine
    indexes of the big table instead of joining it and reading all of it.
    """
    for word in value.split()[:5]:
        models = AssetModel.objects.filter(
            Q(name__icontains=word) | Q(manufacturer__icontains=word)
        ).order_by()
        holders = User.objects.filter(full_name__icontains=word).order_by()
        queryset = queryset.filter(
            Q(tag__icontains=word)
            | Q(serial__icontains=word)
            | Q(model_id__in=list(models.values_list("pk", flat=True)))
            | Q(holder_id__in=list(holders.values_list("pk", flat=True)[:500]))
        )
    return queryset


class AssetFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search", label="Tag, serial number, model or holder")
    state = django_filters.MultipleChoiceFilter(choices=AssetState.choices)
    category = django_filters.NumberFilter(field_name="model__category_id")
    model = django_filters.NumberFilter(field_name="model_id")
    site = django_filters.NumberFilter(field_name="location__site_id")
    location = django_filters.NumberFilter(field_name="location_id")
    holder = django_filters.NumberFilter(field_name="holder_id")
    warranty_days = django_filters.NumberFilter(
        method="warranty", label="The warranty ends within this many days"
    )
    ordering = django_filters.OrderingFilter(
        fields=[("tag", "tag"), ("warranty_until", "warranty_until"), ("created_at", "created_at")]
    )

    class Meta:
        model = Asset
        fields: list[str] = []

    def search(self, queryset: QuerySet[Asset], name: str, value: str) -> QuerySet[Asset]:
        return search_assets(queryset, value)

    def warranty(self, queryset: QuerySet[Asset], name: str, value: Any) -> QuerySet[Asset]:
        today = timezone.localdate()
        days = max(0, min(int(value), 3650))
        return queryset.filter(warranty_until__range=(today, today + timedelta(days=days)))


def label(asset: Asset) -> dict[str, Any]:
    url = f"{settings.PUBLIC_URL}/a/{asset.tag}"
    return {
        "id": asset.pk,
        "tag": asset.tag,
        "model_name": str(asset.model),
        "serial": asset.serial,
        "url": url,
        # Level Q still reads when a quarter of the label is scratched.
        "qr": segno.make(url, error="q", micro=False).svg_data_uri(border=2, scale=4),
    }


class AssetViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet[Asset]):
    access = {
        "list": IT_AND_AUDIT,
        "retrieve": IT_AND_AUDIT,
        "by_tag": IT_AND_AUDIT,
        "history": IT_AND_AUDIT,
        "verify": IT_AND_AUDIT,
        "labels": IT_AND_AUDIT,
        "export": IT_AND_AUDIT,
        "create": IT,
        "partial_update": IT,
        "relocate": IT,
        "start_repair": IT,
        "finish_repair": IT,
        "found": IT,
        "lost": MANAGER,
        "retire": MANAGER,
    }
    serializer_class = AssetSerializer
    filterset_class = AssetFilter
    queryset = Asset.objects.none()

    def get_queryset(self) -> QuerySet[Asset]:
        return Asset.objects.select_related("model__category", "location__site", "holder").order_by(
            "tag"
        )

    def get_serializer_class(self) -> Any:
        return AssetListSerializer if self.action == "list" else AssetSerializer

    def filter_queryset(self, queryset: QuerySet[Any]) -> QuerySet[Any]:
        # Filters belong to the list. A single thing is found by its id alone.
        return super().filter_queryset(queryset) if self.action in {"list", "export"} else queryset

    def _asset(self, pk: int) -> Response:
        return Response(AssetSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(request=AssetCreateSerializer, responses={201: AssetSerializer})
    def create(self, request: Request) -> Response:
        form = AssetCreateSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        asset = services.register(current(request), form.validated_data)
        response = self._asset(asset.pk)
        response.status_code = status.HTTP_201_CREATED
        return response

    @extend_schema(request=AssetWriteSerializer(partial=True), responses=AssetSerializer)
    def partial_update(self, request: Request, pk: str) -> Response:
        asset = self.get_object()
        form = AssetWriteSerializer(asset, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        services.describe(current(request), asset.pk, form.validated_data)
        return self._asset(asset.pk)

    @extend_schema(responses=AssetSerializer)
    @action(detail=False, methods=["get"], url_path=r"by-tag/(?P<tag>[^/]+)")
    def by_tag(self, request: Request, tag: str) -> Response:
        if not re.fullmatch(TAG_PATTERN, tag):
            raise Http404  # No such number can exist, and PostgreSQL refuses some characters.
        asset = get_object_or_404(self.get_queryset(), tag__iexact=tag)
        return Response(AssetSerializer(asset).data)

    @extend_schema(responses=MovementSerializer(many=True), filters=False)
    @action(detail=True, methods=["get"], filterset_class=None)
    def history(self, request: Request, pk: str) -> Response:
        rows = (
            Movement.objects.filter(asset=self.get_object())
            .select_related(
                "actor",
                "from_holder",
                "to_holder",
                "from_location__site",
                "to_location__site",
            )
            .order_by("-seq")
        )
        pages = Pages()
        page = pages.paginate_queryset(rows, request, view=self) or []
        return pages.get_paginated_response(MovementSerializer(page, many=True).data)

    @extend_schema(responses=LedgerCheckSerializer)
    @action(detail=True, methods=["get"])
    def verify(self, request: Request, pk: str) -> Response:
        asset = self.get_object()
        found = ledger.differences(asset.pk)
        body = {
            "ok": not found,
            "assets": 1,
            "movements": asset.movements.count(),
            "differences": found,
        }
        return Response(LedgerCheckSerializer(body).data)

    @extend_schema(
        parameters=[OpenApiParameter("ids", OpenApiTypes.STR, description="1,2,3", required=True)],
        responses=LabelSerializer(many=True),
        filters=False,
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def labels(self, request: Request) -> Response:
        raw = request.query_params.get("ids", "")
        ids = [int(part) for part in raw.split(",") if part.isdecimal() and len(part) < 19]
        assets = self.get_queryset().filter(pk__in=ids[:LABELS_PER_PAGE])
        return Response(LabelSerializer([label(asset) for asset in assets], many=True).data)

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.BINARY})
    @action(detail=False, methods=["get"], url_path="export.csv", pagination_class=None)
    def export(self, request: Request) -> HttpResponse:
        assets = self.filter_queryset(self.get_queryset())[:EXPORT_LIMIT]
        return csv_response(
            "equipment.csv",
            [*importing.COLUMNS, "state", "holder"],
            (
                [
                    asset.tag,
                    asset.serial,
                    asset.model.category.name,
                    asset.model.manufacturer,
                    asset.model.name,
                    asset.location.site.name,
                    asset.location.name,
                    asset.purchased_on,
                    asset.warranty_until,
                    asset.notes,
                    asset.state,
                    asset.holder.full_name if asset.holder else "",
                ]
                for asset in assets
            ),
        )

    @extend_schema(request=RelocateSerializer, responses=AssetSerializer)
    @action(detail=True, methods=["post"])
    def relocate(self, request: Request, pk: str) -> Response:
        asset = self.get_object()
        form = RelocateSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.relocate(current(request), asset.pk, **form.validated_data)
        return self._asset(asset.pk)

    def _with_note(self, request: Request, step: Any) -> Response:
        asset = self.get_object()
        form = NoteSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        step(current(request), asset.pk, form.validated_data["note"])
        return self._asset(asset.pk)

    @extend_schema(request=NoteSerializer, responses=AssetSerializer)
    @action(detail=True, methods=["post"], url_path="start-repair")
    def start_repair(self, request: Request, pk: str) -> Response:
        return self._with_note(request, services.start_repair)

    @extend_schema(request=NoteSerializer, responses=AssetSerializer)
    @action(detail=True, methods=["post"], url_path="finish-repair")
    def finish_repair(self, request: Request, pk: str) -> Response:
        return self._with_note(request, services.finish_repair)

    @extend_schema(request=NoteSerializer, responses=AssetSerializer)
    @action(detail=True, methods=["post"])
    def lost(self, request: Request, pk: str) -> Response:
        return self._with_note(request, services.mark_lost)

    @extend_schema(request=FoundSerializer, responses=AssetSerializer)
    @action(detail=True, methods=["post"])
    def found(self, request: Request, pk: str) -> Response:
        asset = self.get_object()
        form = FoundSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.mark_found(current(request), asset.pk, **form.validated_data)
        return self._asset(asset.pk)

    @extend_schema(request=NoteSerializer, responses=AssetSerializer)
    @action(detail=True, methods=["post"])
    def retire(self, request: Request, pk: str) -> Response:
        return self._with_note(request, services.retire)


def assignment_rows() -> QuerySet[Assignment]:
    return Assignment.objects.select_related(
        "asset__model__category", "holder", "issued_by", "received_by"
    ).order_by("-issued_at", "-id")


class AssignmentFilter(django_filters.FilterSet):
    status = django_filters.MultipleChoiceFilter(choices=AssignmentStatus.choices)
    holder = django_filters.NumberFilter(field_name="holder_id")
    asset = django_filters.NumberFilter(field_name="asset_id")
    ticket = django_filters.NumberFilter(field_name="ticket_id")

    class Meta:
        model = Assignment
        fields: list[str] = []


class AssignmentViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet[Assignment]
):
    """Hand-overs as the IT team sees them."""

    access = {
        "list": IT_AND_AUDIT,
        "retrieve": IT_AND_AUDIT,
        "create": IT,
        "cancel": IT,
        "receive": IT,
        "close_unsigned": MANAGER,
    }
    serializer_class = AssignmentSerializer
    filterset_class = AssignmentFilter
    queryset = Assignment.objects.none()

    def get_queryset(self) -> QuerySet[Assignment]:
        return assignment_rows()

    def _paper(self, pk: int) -> Response:
        return Response(AssignmentSerializer(assignment_rows().get(pk=pk)).data)

    @extend_schema(request=IssueSerializer, responses={201: IssuedSerializer}, filters=False)
    def create(self, request: Request) -> Response:
        form = IssueSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        ticket = data.get("ticket")
        created = services.issue(
            current(request),
            holder_id=data["holder"].pk,
            asset_ids=data["assets"],
            note=data.get("note", ""),
            ticket_id=ticket.pk if ticket else None,
        )
        rows = assignment_rows().filter(pk__in=[one.pk for one in created])
        return Response(IssuedSerializer({"created": rows}).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ReasonSerializer, responses=AssignmentSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: str) -> Response:
        assignment = self.get_object()
        form = ReasonSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.cancel_offer(current(request), assignment.pk, form.validated_data["reason"])
        return self._paper(assignment.pk)

    @extend_schema(request=ReceiveSerializer, responses=AssignmentSerializer)
    @action(detail=True, methods=["post"])
    def receive(self, request: Request, pk: str) -> Response:
        assignment = self.get_object()
        form = ReceiveSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.receive(current(request), assignment.pk, **form.validated_data)
        return self._paper(assignment.pk)

    @extend_schema(request=ReasonSerializer, responses=AssignmentSerializer)
    @action(detail=True, methods=["post"], url_path="close-unsigned")
    def close_unsigned(self, request: Request, pk: str) -> Response:
        assignment = self.get_object()
        form = ReasonSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.close_unsigned(current(request), assignment.pk, form.validated_data["reason"])
        return self._paper(assignment.pk)


class MyKitViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet[Assignment]):
    """The signed-in person's own equipment. Everybody sees only their own here, IT too."""

    access = {
        "list": EVERYONE,
        "retrieve": EVERYONE,
        "confirm": WORKERS,
        "decline": WORKERS,
        "start_return": WORKERS,
        "stop_return": WORKERS,
        "confirm_return": WORKERS,
    }
    serializer_class = AssignmentSerializer
    filterset_class = AssignmentFilter
    queryset = Assignment.objects.none()

    def get_queryset(self) -> QuerySet[Assignment]:
        return assignment_rows().filter(holder=current(self.request))

    def _paper(self, pk: int) -> Response:
        return Response(AssignmentSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(
        request=ConfirmSerializer, responses=AssignmentSerializer(many=True), filters=False
    )
    @action(detail=False, methods=["post"], pagination_class=None)
    def confirm(self, request: Request) -> Response:
        form = ConfirmSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        done = services.confirm(current(request), form.validated_data["ids"])
        rows = self.get_queryset().filter(pk__in=[one.pk for one in done])
        return Response(AssignmentSerializer(rows, many=True).data)

    @extend_schema(request=ReasonSerializer, responses=AssignmentSerializer)
    @action(detail=True, methods=["post"])
    def decline(self, request: Request, pk: str) -> Response:
        assignment = self.get_object()
        form = ReasonSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.decline(current(request), assignment.pk, form.validated_data["reason"])
        return self._paper(assignment.pk)

    @extend_schema(request=OptionalNoteSerializer, responses=AssignmentSerializer)
    @action(detail=True, methods=["post"], url_path="start-return")
    def start_return(self, request: Request, pk: str) -> Response:
        assignment = self.get_object()
        form = OptionalNoteSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.start_return(current(request), assignment.pk, **form.validated_data)
        return self._paper(assignment.pk)

    @extend_schema(request=OptionalReasonSerializer, responses=AssignmentSerializer)
    @action(detail=True, methods=["post"], url_path="stop-return")
    def stop_return(self, request: Request, pk: str) -> Response:
        assignment = self.get_object()
        form = OptionalReasonSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.stop_return(current(request), assignment.pk, **form.validated_data)
        return self._paper(assignment.pk)

    @extend_schema(request=None, responses=AssignmentSerializer)
    @action(detail=True, methods=["post"], url_path="confirm-return")
    def confirm_return(self, request: Request, pk: str) -> Response:
        assignment = self.get_object()
        services.confirm_return(current(request), assignment.pk)
        return self._paper(assignment.pk)


class ImportViewSet(mixins.RetrieveModelMixin, GenericViewSet[ImportBatch]):
    access = {"create": IT, "retrieve": IT, "apply": IT, "template": IT}
    serializer_class = ImportSerializer
    queryset = ImportBatch.objects.none()

    def get_queryset(self) -> QuerySet[ImportBatch]:
        return ImportBatch.objects.filter(created_by=current(self.request))

    def get_throttles(self) -> list[Any]:
        return [UploadThrottle()] if self.action == "create" else []

    def get_parsers(self) -> list[Any]:
        if getattr(self, "action_map", {}).get("post") == "create":
            return [MultiPartParser()]
        return super().get_parsers()

    @extend_schema(
        request={"multipart/form-data": ImportUploadSerializer},
        responses={201: ImportSerializer},
    )
    def create(self, request: Request) -> Response:
        form = ImportUploadSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        upload = form.validated_data["file"]
        raw = upload.read(settings.IMPORT_MAX_BYTES + 1)
        batch = importing.preview(current(request), upload.name, raw)
        return Response(ImportSerializer(batch).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ImportApplySerializer, responses=ImportSerializer)
    @action(detail=True, methods=["post"])
    def apply(self, request: Request, pk: str) -> Response:
        batch = self.get_object()
        form = ImportApplySerializer(data=request.data)
        form.is_valid(raise_exception=True)
        batch = importing.apply(current(request), batch.pk, **form.validated_data)
        return Response(ImportSerializer(batch).data)

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.BINARY})
    @action(detail=False, methods=["get"], url_path="template.csv")
    def template(self, request: Request) -> HttpResponse:
        buffer = io.StringIO()
        csv.writer(buffer, lineterminator="\r\n").writerow(importing.COLUMNS)
        return HttpResponse(
            "\ufeff" + buffer.getvalue(),
            content_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="equipment-template.csv"'},
        )
