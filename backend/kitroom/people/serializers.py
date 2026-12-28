from typing import Any
from zoneinfo import available_timezones

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from kitroom.people.models import (
    AccessEvent,
    ApiToken,
    Holiday,
    Language,
    Role,
    Site,
    User,
    WorkingHours,
)


class SiteSerializer(serializers.ModelSerializer[Site]):
    class Meta:
        model = Site
        fields = ["id", "name", "timezone"]


class PersonRefSerializer(serializers.ModelSerializer[User]):
    class Meta:
        model = User
        fields = ["id", "full_name"]


class MeSerializer(serializers.ModelSerializer[User]):
    site = SiteSerializer()

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "role", "language", "site"]


class SessionSerializer(serializers.Serializer[Any]):
    person = MeSerializer(allow_null=True)


class LoginSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField()
    password = serializers.CharField(max_length=200, trim_whitespace=False)


class PreferencesSerializer(serializers.Serializer[Any]):
    language = serializers.ChoiceField(choices=Language.choices)


class PasswordChangeSerializer(serializers.Serializer[Any]):
    old_password = serializers.CharField(max_length=200, trim_whitespace=False)
    password = serializers.CharField(max_length=200, trim_whitespace=False)


class InvitationSecretSerializer(serializers.Serializer[Any]):
    secret = serializers.CharField(max_length=100)


class InvitationInfoSerializer(serializers.Serializer[Any]):
    full_name = serializers.CharField()
    email = serializers.EmailField()
    language = serializers.ChoiceField(choices=Language.choices)


class InvitationAcceptSerializer(InvitationSecretSerializer):
    password = serializers.CharField(max_length=200, trim_whitespace=False)


class TokenSerializer(serializers.ModelSerializer[ApiToken]):
    class Meta:
        model = ApiToken
        fields = ["id", "name", "hint", "can_write", "created_at", "expires_at", "last_used_at"]


class TokenCreateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=60)
    can_write = serializers.BooleanField(default=False)
    days = serializers.IntegerField(min_value=1, max_value=365, default=90)


class NewTokenSerializer(TokenSerializer):
    # Shown once. The server keeps only a hash of it.
    secret = serializers.CharField()

    class Meta(TokenSerializer.Meta):
        fields = [*TokenSerializer.Meta.fields, "secret"]


class PersonSerializer(serializers.ModelSerializer[User]):
    site = SiteSerializer()
    items_held = serializers.IntegerField(read_only=True)
    can_sign_in = serializers.SerializerMethodField()
    leaving_on = serializers.DateField(read_only=True, allow_null=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "job_title",
            "department",
            "site",
            "role",
            "language",
            "is_active",
            "can_sign_in",
            "items_held",
            "leaving_on",
        ]

    @extend_schema_field(serializers.BooleanField())
    def get_can_sign_in(self, person: User) -> bool:
        return person.is_active and person.has_usable_password()


class PersonWriteSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(max_length=254)
    full_name = serializers.CharField(max_length=120)
    job_title = serializers.CharField(max_length=120, required=False, allow_blank=True)
    department = serializers.CharField(max_length=80, required=False, allow_blank=True)
    site = serializers.PrimaryKeyRelatedField(queryset=Site.objects.all())
    language = serializers.ChoiceField(choices=Language.choices, required=False)


class PersonCreateSerializer(PersonWriteSerializer):
    role = serializers.ChoiceField(choices=Role.choices, default=Role.EMPLOYEE)
    invite_now = serializers.BooleanField(default=True)


class RoleSerializer(serializers.Serializer[Any]):
    role = serializers.ChoiceField(choices=Role.choices)


class ReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500)


class AccessEventSerializer(serializers.ModelSerializer[AccessEvent]):
    actor = PersonRefSerializer(allow_null=True)
    data = serializers.DictField()  # type: ignore[assignment]

    class Meta:
        model = AccessEvent
        fields = ["id", "kind", "actor", "data", "created_at"]


class GrantsSerializer(serializers.Serializer[Any]):
    tokens = serializers.IntegerField()
    open_invitations = serializers.IntegerField()
    accepted = PersonRefSerializer(many=True)


class AccessSerializer(serializers.Serializer[Any]):
    grants = GrantsSerializer()
    events = AccessEventSerializer(many=True)


class WorkingHoursSerializer(serializers.ModelSerializer[WorkingHours]):
    weekday = serializers.IntegerField(min_value=0, max_value=6)

    class Meta:
        model = WorkingHours
        fields = ["weekday", "opens", "closes"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["closes"] <= attrs["opens"]:
            raise serializers.ValidationError(
                {"closes": "Closing time must be later than opening time."}, code="closes_early"
            )
        return attrs


class HolidaySerializer(serializers.ModelSerializer[Holiday]):
    class Meta:
        model = Holiday
        fields = ["date", "name"]


class SiteCalendarSerializer(serializers.Serializer[Any]):
    timezone = serializers.CharField(max_length=60)
    hours = WorkingHoursSerializer(many=True, allow_empty=False)
    holidays = HolidaySerializer(many=True)

    def validate_timezone(self, value: str) -> str:
        if value not in available_timezones():
            raise serializers.ValidationError("Unknown time zone.", code="unknown_timezone")
        return value

    def validate_hours(self, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len({row["weekday"] for row in value}) != len(value):
            raise serializers.ValidationError("A weekday is listed twice.", code="duplicate")
        return value

    def validate_holidays(self, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len({row["date"] for row in value}) != len(value):
            raise serializers.ValidationError("A date is listed twice.", code="duplicate")
        return value
