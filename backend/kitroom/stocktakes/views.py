from typing import Any

import django_filters
from django.db.models import Count, Q, QuerySet
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, serializers, status
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from kitroom.core.access import IT, IT_AND_AUDIT, current
from kitroom.core.csvout import csv_response
from kitroom.core.pagination import Pages
from kitroom.equipment.models import Location
from kitroom.equipment.serializers import LocationSerializer
from kitroom.people.models import Site
from kitroom.people.serializers import PersonRefSerializer, SiteSerializer
from kitroom.stocktakes import services
from kitroom.stocktakes.models import Stocktake, StocktakeItem, StocktakeResult, StocktakeStatus
from kitroom.tickets.serializers import AssetRefSerializer


class CountsSerializer(serializers.Serializer[Any]):
    expected = serializers.IntegerField()
    pending = serializers.IntegerField()
    found = serializers.IntegerField()
    missing = serializers.IntegerField()
    moved = serializers.IntegerField()
    unexpected = serializers.IntegerField()
    unknown = serializers.IntegerField()


class StocktakeSerializer(serializers.ModelSerializer[Stocktake]):
    site = SiteSerializer()
    location = LocationSerializer(allow_null=True)
    opened_by = PersonRefSerializer()
    closed_by = PersonRefSerializer(allow_null=True)
    counts = CountsSerializer(source="*")

    class Meta:
        model = Stocktake
        fields = [
            "id",
            "site",
            "location",
            "include_issued",
            "status",
            "note",
            "opened_by",
            "opened_at",
            "closed_by",
            "closed_at",
            "counts",
        ]


class StocktakeStartSerializer(serializers.Serializer[Any]):
    site = serializers.PrimaryKeyRelatedField(queryset=Site.objects.all())
    location = serializers.PrimaryKeyRelatedField(
        queryset=Location.objects.all(), required=False, allow_null=True
    )
    include_issued = serializers.BooleanField(default=False)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class StocktakeItemSerializer(serializers.ModelSerializer[StocktakeItem]):
    asset = AssetRefSerializer(allow_null=True)
    recorded_location = LocationSerializer(allow_null=True)
    recorded_holder = PersonRefSerializer(allow_null=True)
    scanned_by = PersonRefSerializer(allow_null=True)

    class Meta:
        model = StocktakeItem
        fields = [
            "id",
            "code",
            "asset",
            "expected",
            "result",
            "recorded_state",
            "recorded_location",
            "recorded_holder",
            "scanned_at",
            "scanned_by",
        ]


class ScanSerializer(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=500)


class ScanResultSerializer(serializers.Serializer[Any]):
    first_time = serializers.BooleanField()
    item = StocktakeItemSerializer()
    stocktake = StocktakeSerializer()


class ItemFilter(django_filters.FilterSet):
    result = django_filters.MultipleChoiceFilter(choices=StocktakeResult.choices)

    class Meta:
        model = StocktakeItem
        fields: list[str] = []


class StocktakeFilter(django_filters.FilterSet):
    status = django_filters.ChoiceFilter(choices=StocktakeStatus.choices)

    class Meta:
        model = Stocktake
        fields: list[str] = []


def item_rows() -> QuerySet[StocktakeItem]:
    return StocktakeItem.objects.select_related(
        "asset__model", "recorded_location__site", "recorded_holder", "scanned_by"
    ).order_by("code", "id")


class StocktakeViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet[Stocktake]):
    access = {
        "list": IT_AND_AUDIT,
        "retrieve": IT_AND_AUDIT,
        "items": IT_AND_AUDIT,
        "act": IT_AND_AUDIT,
        "create": IT,
        "scan": IT,
        "close": IT,
        "cancel": IT,
    }
    serializer_class = StocktakeSerializer
    filterset_class = StocktakeFilter
    queryset = Stocktake.objects.none()

    def get_queryset(self) -> QuerySet[Stocktake]:
        counts = {
            result.value: Count("items", filter=Q(items__result=result))
            for result in StocktakeResult
        }
        return (
            Stocktake.objects.select_related("site", "location__site", "opened_by", "closed_by")
            .annotate(expected=Count("items", filter=Q(items__expected=True)), **counts)
            .order_by("-id")
        )

    def filter_queryset(self, queryset: QuerySet[Any]) -> QuerySet[Any]:
        return super().filter_queryset(queryset) if self.action == "list" else queryset

    def _one(self, pk: int, code: int = status.HTTP_200_OK) -> Response:
        return Response(StocktakeSerializer(self.get_queryset().get(pk=pk)).data, status=code)

    @extend_schema(request=StocktakeStartSerializer, responses={201: StocktakeSerializer})
    def create(self, request: Request) -> Response:
        form = StocktakeStartSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        stocktake = services.start(current(request), form.validated_data)
        return self._one(stocktake.pk, status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[
            OpenApiParameter("result", OpenApiTypes.STR, many=True, enum=StocktakeResult.values)
        ],
        responses=StocktakeItemSerializer(many=True),
        filters=False,
    )
    @action(detail=True, methods=["get"])
    def items(self, request: Request, pk: str) -> Response:
        rows = item_rows().filter(stocktake=self.get_object())
        form = ItemFilter(request.query_params, queryset=rows)
        pages = Pages()
        page = pages.paginate_queryset(form.qs, request, view=self) or []
        return pages.get_paginated_response(StocktakeItemSerializer(page, many=True).data)

    @extend_schema(request=ScanSerializer, responses=ScanResultSerializer)
    @action(detail=True, methods=["post"])
    def scan(self, request: Request, pk: str) -> Response:
        stocktake = self.get_object()
        form = ScanSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        item, first_time = services.scan(
            current(request), stocktake.pk, form.validated_data["code"]
        )
        body = {
            "first_time": first_time,
            "item": item_rows().get(pk=item.pk),
            "stocktake": self.get_queryset().get(pk=stocktake.pk),
        }
        return Response(ScanResultSerializer(body).data)

    @extend_schema(request=None, responses=StocktakeSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request: Request, pk: str) -> Response:
        return self._one(services.close(current(request), self.get_object().pk).pk)

    @extend_schema(request=None, responses=StocktakeSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: str) -> Response:
        return self._one(services.cancel(current(request), self.get_object().pk).pk)

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.BINARY}, filters=False)
    @action(detail=True, methods=["get"], url_path="act.csv")
    def act(self, request: Request, pk: str) -> HttpResponse:
        stocktake = self.get_object()
        rows = item_rows().filter(stocktake=stocktake)
        return csv_response(
            f"stocktake-{stocktake.pk}.csv",
            [
                "code",
                "model",
                "result",
                "recorded_state",
                "recorded_place",
                "recorded_holder",
                "scanned_at",
                "scanned_by",
            ],
            (
                [
                    item.code,
                    str(item.asset.model) if item.asset else "",
                    item.result,
                    item.recorded_state,
                    str(item.recorded_location or ""),
                    str(item.recorded_holder or ""),
                    item.scanned_at.isoformat(timespec="seconds") if item.scanned_at else "",
                    str(item.scanned_by or ""),
                ]
                for item in rows
            ),
        )
