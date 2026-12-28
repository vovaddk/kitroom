from typing import Any

import django_filters
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.db import transaction
from django.db.models import Count, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce
from django.middleware.csrf import get_token
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from kitroom.core.access import (
    EVERYONE,
    IT,
    IT_AND_AUDIT,
    MANAGER,
    OVERSIGHT,
    PUBLIC,
    browser,
    current,
)
from kitroom.core.errors import DomainError
from kitroom.equipment.models import Assignment
from kitroom.leaving.models import Offboarding, OffboardingStatus
from kitroom.people import services
from kitroom.people.models import ApiToken, Holiday, Role, Site, User, WorkingHours, digest
from kitroom.people.serializers import (
    AccessSerializer,
    InvitationAcceptSerializer,
    InvitationInfoSerializer,
    InvitationSecretSerializer,
    LoginSerializer,
    NewTokenSerializer,
    PasswordChangeSerializer,
    PersonCreateSerializer,
    PersonSerializer,
    PersonWriteSerializer,
    PreferencesSerializer,
    ReasonSerializer,
    RoleSerializer,
    SessionSerializer,
    SiteCalendarSerializer,
    SiteSerializer,
    TokenCreateSerializer,
    TokenSerializer,
)


class LoginAccountThrottle(SimpleRateThrottle):
    """Limits guesses against one account, no matter where they come from."""

    scope = "login_account"

    def get_cache_key(self, request: Request, view: APIView) -> str:
        email = request.data.get("email", "") if isinstance(request.data, dict) else ""
        return f"login:{digest(str(email).strip().lower())}"


class LoginAddressThrottle(SimpleRateThrottle):
    scope = "login_address"

    def get_cache_key(self, request: Request, view: APIView) -> str:
        return f"login-from:{self.get_ident(request)}"


class PasswordThrottle(SimpleRateThrottle):
    """Whoever finds an open session must not be able to guess the password behind it."""

    scope = "password"

    def get_cache_key(self, request: Request, view: APIView) -> str:
        return f"password:{current(request).pk}"


class InvitationThrottle(SimpleRateThrottle):
    scope = "invitation"

    def get_cache_key(self, request: Request, view: APIView) -> str:
        return f"invitation:{self.get_ident(request)}"


def _session(user: User | None) -> Response:
    return Response(SessionSerializer({"person": user}).data)


class SessionView(APIView):
    access = {"get": PUBLIC, "patch": browser(EVERYONE)}

    @extend_schema(operation_id="session_get", responses=SessionSerializer)
    def get(self, request: Request) -> Response:
        get_token(request._request)  # sets the CSRF cookie the interface sends back
        return _session(request.user if isinstance(request.user, User) else None)

    @extend_schema(
        operation_id="session_update", request=PreferencesSerializer, responses=SessionSerializer
    )
    def patch(self, request: Request) -> Response:
        form = PreferencesSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        user = current(request)
        user.language = form.validated_data["language"]
        user.save(update_fields=["language"])
        return _session(user)


class LoginView(APIView):
    access = {"post": PUBLIC}
    throttle_classes = [LoginAddressThrottle, LoginAccountThrottle]

    def check_throttles(self, request: Request) -> None:
        """Stops at the first refusal.

        DRF asks all throttles, and each writes down the attempt. One computer could then fill the
        shared cache with invented addresses and push out the counters of real accounts.
        """
        for throttle in self.get_throttles():
            if not throttle.allow_request(request, self):
                self.throttled(request, throttle.wait() or 0)

    @extend_schema(
        operation_id="session_login", request=LoginSerializer, responses=SessionSerializer
    )
    def post(self, request: Request) -> Response:
        # DRF checks CSRF only for people who are signed in already. Without this another site
        # could sign a visitor in to somebody else's account.
        SessionAuthentication().enforce_csrf(request)
        form = LoginSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        user = authenticate(
            request._request,
            username=form.validated_data["email"].strip().lower(),
            password=form.validated_data["password"],
        )
        if not isinstance(user, User):
            raise DomainError("login_failed", "The address or the password is wrong.", status=400)
        login(request._request, user)
        return _session(user)


class LogoutView(APIView):
    access = {"post": browser(EVERYONE)}

    @extend_schema(operation_id="session_logout", request=None, responses=SessionSerializer)
    def post(self, request: Request) -> Response:
        logout(request._request)
        return _session(None)


class PasswordView(APIView):
    access = {"post": browser(EVERYONE)}
    throttle_classes = [PasswordThrottle]

    @extend_schema(
        operation_id="session_password",
        request=PasswordChangeSerializer,
        responses=SessionSerializer,
    )
    def post(self, request: Request) -> Response:
        form = PasswordChangeSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        user = services.change_password(
            current(request), form.validated_data["old_password"], form.validated_data["password"]
        )
        update_session_auth_hash(request._request, user)  # keeps only this browser signed in
        return _session(user)


class InvitationInspectView(APIView):
    access = {"post": PUBLIC}
    throttle_classes = [InvitationThrottle]

    @extend_schema(
        operation_id="invitation_inspect",
        request=InvitationSecretSerializer,
        responses=InvitationInfoSerializer,
    )
    def post(self, request: Request) -> Response:
        form = InvitationSecretSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        person = services.inspect_invitation(form.validated_data["secret"])
        return Response(InvitationInfoSerializer(person).data)


class InvitationAcceptView(APIView):
    access = {"post": PUBLIC}
    throttle_classes = [InvitationThrottle]

    @extend_schema(
        operation_id="invitation_accept",
        request=InvitationAcceptSerializer,
        responses=SessionSerializer,
    )
    def post(self, request: Request) -> Response:
        SessionAuthentication().enforce_csrf(request)
        form = InvitationAcceptSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        person = services.accept_invitation(**form.validated_data)
        login(request._request, person, backend="django.contrib.auth.backends.ModelBackend")
        return _session(person)


class TokenViewSet(GenericViewSet[ApiToken]):
    access = {
        "list": browser(EVERYONE),
        "create": browser(EVERYONE),
        "destroy": browser(EVERYONE),
    }
    serializer_class = TokenSerializer
    pagination_class = None
    queryset = ApiToken.objects.none()

    def get_queryset(self) -> QuerySet[ApiToken]:
        return ApiToken.objects.filter(user=current(self.request), revoked_at=None)

    def list(self, request: Request) -> Response:
        return Response(TokenSerializer(self.get_queryset(), many=True).data)

    @extend_schema(request=TokenCreateSerializer, responses={201: NewTokenSerializer})
    def create(self, request: Request) -> Response:
        form = TokenCreateSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        token, secret = services.create_token(current(request), **form.validated_data)
        body = {**TokenSerializer(token).data, "secret": secret}
        return Response(body, status=status.HTTP_201_CREATED)

    def destroy(self, request: Request, pk: str) -> Response:
        services.revoke_token(current(request), self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)


class PersonFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="search", label="Name or address")
    role = django_filters.ChoiceFilter(choices=Role.choices)
    site = django_filters.NumberFilter(field_name="site_id")
    active = django_filters.BooleanFilter(field_name="is_active")

    class Meta:
        model = User
        fields: list[str] = []

    def search(self, queryset: QuerySet[User], name: str, value: str) -> QuerySet[User]:
        return queryset.filter(Q(full_name__icontains=value) | Q(email__icontains=value))


def people_with_counts() -> QuerySet[User]:
    held = (
        Assignment.objects.open()
        .filter(holder=OuterRef("pk"))
        .order_by()
        .values("holder")
        .annotate(n=Count("pk"))
        .values("n")
    )
    leaving = Offboarding.objects.filter(
        person=OuterRef("pk"), status=OffboardingStatus.OPEN
    ).values("last_day")
    return User.objects.select_related("site").annotate(
        items_held=Coalesce(Subquery(held), 0), leaving_on=Subquery(leaving[:1])
    )


class PersonViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet[User]):
    access = {
        "list": IT_AND_AUDIT,
        "retrieve": IT_AND_AUDIT,
        "create": browser(IT),
        "partial_update": browser(IT),
        "invite": browser(IT),
        "role": browser(MANAGER),
        "access_overview": OVERSIGHT,
        "revoke_access": browser(MANAGER),
        "restore_access": browser(MANAGER),
    }
    serializer_class = PersonSerializer
    filterset_class = PersonFilter
    queryset = User.objects.none()

    def get_queryset(self) -> QuerySet[User]:
        return people_with_counts().order_by("full_name", "id")

    def _person(self, pk: int) -> Response:
        return Response(PersonSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(request=PersonCreateSerializer, responses={201: PersonSerializer})
    def create(self, request: Request) -> Response:
        form = PersonCreateSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        person = services.create_person(current(request), **form.validated_data)
        response = self._person(person.pk)
        response.status_code = status.HTTP_201_CREATED
        return response

    @extend_schema(request=PersonWriteSerializer(partial=True), responses=PersonSerializer)
    def partial_update(self, request: Request, pk: str) -> Response:
        person = self.get_object()
        form = PersonWriteSerializer(data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        services.update_person(current(request), person.pk, form.validated_data)
        return self._person(person.pk)

    @extend_schema(request=None, responses={204: OpenApiResponse()})
    @action(detail=True, methods=["post"])
    def invite(self, request: Request, pk: str) -> Response:
        services.invite(current(request), self.get_object().pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=RoleSerializer, responses=PersonSerializer)
    @action(detail=True, methods=["post"])
    def role(self, request: Request, pk: str) -> Response:
        person = self.get_object()
        form = RoleSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.change_role(current(request), person.pk, form.validated_data["role"])
        return self._person(person.pk)

    @extend_schema(responses=AccessSerializer)
    @action(detail=True, methods=["get"], url_path="access")
    def access_overview(self, request: Request, pk: str) -> Response:
        person = self.get_object()
        events = person.access_events.select_related("actor")[:100]
        return Response(
            AccessSerializer({"grants": services.grants_of(person), "events": events}).data
        )

    @extend_schema(request=ReasonSerializer, responses=PersonSerializer)
    @action(detail=True, methods=["post"], url_path="revoke-access")
    def revoke_access(self, request: Request, pk: str) -> Response:
        person = self.get_object()
        form = ReasonSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        services.revoke_access(current(request), person.pk, form.validated_data["reason"])
        return self._person(person.pk)

    @extend_schema(request=None, responses=PersonSerializer)
    @action(detail=True, methods=["post"], url_path="restore-access")
    def restore_access(self, request: Request, pk: str) -> Response:
        person = self.get_object()
        services.restore_access(current(request), person.pk)
        return self._person(person.pk)


class SiteViewSet(mixins.ListModelMixin, GenericViewSet[Site]):
    access = {
        "list": EVERYONE,
        "create": MANAGER,
        "calendar": IT_AND_AUDIT,
        "set_calendar": MANAGER,
    }
    serializer_class = SiteSerializer
    pagination_class = None
    queryset = Site.objects.all()

    @extend_schema(request=SiteSerializer, responses={201: SiteSerializer})
    def create(self, request: Request) -> Response:
        form = SiteSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        with transaction.atomic():
            site = form.save()
            # A site without hours would have no working time at all, so it starts with a usual
            # week that the manager can change.
            WorkingHours.objects.bulk_create(
                WorkingHours(site=site, weekday=day, opens="09:00", closes="18:00")
                for day in range(5)
            )
        return Response(form.data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=SiteCalendarSerializer)
    @action(detail=True, methods=["get"])
    def calendar(self, request: Request, pk: str) -> Response:
        return Response(self._calendar(self.get_object()))

    @extend_schema(request=SiteCalendarSerializer, responses=SiteCalendarSerializer)
    @calendar.mapping.put
    def set_calendar(self, request: Request, pk: str) -> Response:
        site = self.get_object()
        form = SiteCalendarSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        data: dict[str, Any] = form.validated_data
        with transaction.atomic():
            site.timezone = data["timezone"]
            site.save(update_fields=["timezone"])
            site.hours.all().delete()
            site.holidays.all().delete()
            WorkingHours.objects.bulk_create(
                WorkingHours(site=site, **row) for row in data["hours"]
            )
            Holiday.objects.bulk_create(Holiday(site=site, **row) for row in data["holidays"])
        site.refresh_from_db()
        return Response(self._calendar(site))

    def _calendar(self, site: Site) -> Any:
        return SiteCalendarSerializer(
            {
                "timezone": site.timezone,
                "hours": site.hours.all(),
                "holidays": site.holidays.all(),
            }
        ).data
