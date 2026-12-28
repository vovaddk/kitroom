from datetime import timedelta
from typing import Any

from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from kitroom.core.access import IT_AND_AUDIT
from kitroom.equipment import ledger
from kitroom.equipment.models import (
    Asset,
    AssetModel,
    AssetState,
    Assignment,
    AssignmentStatus,
    Movement,
    MovementKind,
)
from kitroom.equipment.serializers import LedgerCheckSerializer
from kitroom.leaving.models import Offboarding, OffboardingStatus
from kitroom.tickets.models import Ticket, TicketKind


class DeskSerializer(serializers.Serializer[Any]):
    tickets_open = serializers.IntegerField()
    tickets_overdue = serializers.IntegerField()
    tickets_unassigned = serializers.IntegerField()
    offers_waiting = serializers.IntegerField()
    returns_waiting = serializers.IntegerField()
    leaving = serializers.IntegerField()
    warranty_30_days = serializers.IntegerField()
    assets = serializers.DictField(child=serializers.IntegerField())


class DeskView(APIView):
    """The numbers of the first page."""

    access = {"get": IT_AND_AUDIT}

    @extend_schema(operation_id="report_desk", responses=DeskSerializer)
    def get(self, request: Request) -> Response:
        now = timezone.now()
        today = timezone.localdate()
        assignments = Assignment.objects.aggregate(
            offers=Count("pk", filter=Q(status=AssignmentStatus.PENDING)),
            returns=Count("pk", filter=Q(status=AssignmentStatus.RETURNING)),
        )
        states = dict.fromkeys((s for s in AssetState.values if s != AssetState.NEW), 0)
        states.update(
            Asset.objects.order_by()
            .values_list("state")
            .annotate(n=Count("pk"))
            .values_list("state", "n")
        )
        tickets = Ticket.objects.open()
        return Response(
            DeskSerializer(
                {
                    "tickets_open": tickets.count(),
                    "tickets_overdue": tickets.overdue(now).count(),
                    "tickets_unassigned": tickets.filter(assignee=None).count(),
                    "offers_waiting": assignments["offers"],
                    "returns_waiting": assignments["returns"],
                    "leaving": Offboarding.objects.filter(status=OffboardingStatus.OPEN).count(),
                    "warranty_30_days": Asset.objects.filter(
                        warranty_until__range=(today, today + timedelta(days=30))
                    )
                    .exclude(state__in=[AssetState.RETIRED, AssetState.LOST])
                    .count(),
                    "assets": states,
                }
            ).data
        )


class ReliabilityQuerySerializer(serializers.Serializer[Any]):
    days = serializers.IntegerField(min_value=1, max_value=3650, default=365)
    min_assets = serializers.IntegerField(min_value=1, max_value=1000, default=3)


class ReliabilityRowSerializer(serializers.Serializer[Any]):
    model_id = serializers.IntegerField()
    model_name = serializers.CharField()
    category_name = serializers.CharField()
    assets = serializers.IntegerField()
    problems = serializers.IntegerField()
    repairs = serializers.IntegerField()
    problems_per_100 = serializers.FloatField()


class ReliabilityView(APIView):
    """Which models break often. Counted per 100 pieces, or the most common model always wins."""

    access = {"get": IT_AND_AUDIT}

    @extend_schema(
        operation_id="report_reliability",
        parameters=[
            ReliabilityQuerySerializer,
        ],
        responses=ReliabilityRowSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        form = ReliabilityQuerySerializer(data=request.query_params)
        form.is_valid(raise_exception=True)
        since = timezone.now() - timedelta(days=form.validated_data["days"])

        def per_model(queryset: Any) -> dict[int, int]:
            return dict(
                queryset.order_by()
                .values("asset__model_id")
                .annotate(n=Count("pk"))
                .values_list("asset__model_id", "n")
            )

        problems = per_model(
            Ticket.objects.filter(
                kind=TicketKind.PROBLEM, asset__isnull=False, created_at__gte=since
            )
        )
        repairs = per_model(
            Movement.objects.filter(kind=MovementKind.REPAIR_STARTED, created_at__gte=since)
        )
        models = (
            AssetModel.objects.select_related("category")
            .annotate(pieces=Count("assets"))
            .filter(pieces__gte=form.validated_data["min_assets"])
        )
        rows: list[dict[str, Any]] = [
            {
                "model_id": model.pk,
                "model_name": str(model),
                "category_name": model.category.name,
                "assets": model.pieces,
                "problems": problems.get(model.pk, 0),
                "repairs": repairs.get(model.pk, 0),
                "problems_per_100": round(100 * problems.get(model.pk, 0) / model.pieces, 1),
            }
            for model in models
        ]
        rows.sort(key=lambda row: (-row["problems_per_100"], -row["repairs"], row["model_name"]))
        return Response(ReliabilityRowSerializer(rows[:50], many=True).data)


class LedgerView(APIView):
    """Replays the whole history and compares it with the present state."""

    access = {"get": IT_AND_AUDIT}

    @extend_schema(operation_id="report_ledger", responses=LedgerCheckSerializer)
    def get(self, request: Request) -> Response:
        found = ledger.differences()
        body = {
            "ok": not found,
            "assets": Asset.objects.count(),
            "movements": Movement.objects.count(),
            "differences": found,
        }
        return Response(LedgerCheckSerializer(body).data)
