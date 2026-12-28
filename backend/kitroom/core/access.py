"""Who may call what.

Every view declares a rule for every action. An action without a rule is closed for everybody, so
a forgotten declaration breaks the feature and not the protection. Rules only say which roles may
call an action; which *objects* a person sees is decided by the querysets (`visible_to`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from rest_framework.permissions import SAFE_METHODS, BasePermission

from kitroom.people.models import ApiToken, Role, User

if TYPE_CHECKING:  # DRF loads this module while it loads its own views
    from rest_framework.request import Request
    from rest_framework.views import APIView


@dataclass(frozen=True)
class Rule:
    roles: frozenset[str]
    public: bool = False
    # Things that hand out or take away access are only for a person in a browser,
    # never for a script with a token.
    browser_only: bool = False


PUBLIC = Rule(frozenset(), public=True)
EVERYONE = Rule(frozenset(Role))
# An auditor account only reads, its own things included.
WORKERS = Rule(frozenset({Role.EMPLOYEE, Role.TECHNICIAN, Role.MANAGER}))
IT = Rule(frozenset({Role.TECHNICIAN, Role.MANAGER}))
IT_AND_AUDIT = Rule(frozenset({Role.TECHNICIAN, Role.MANAGER, Role.AUDITOR}))
MANAGER = Rule(frozenset({Role.MANAGER}))
OVERSIGHT = Rule(frozenset({Role.MANAGER, Role.AUDITOR}))


def browser(rule: Rule) -> Rule:
    return Rule(rule.roles, public=rule.public, browser_only=True)


def rule_for(view: APIView, method: str) -> Rule | None:
    rules = cast(Mapping[str, Rule], getattr(view, "access", {}))
    action = getattr(view, "action", None) or method.lower()
    return rules.get(action)


class Access(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        if request.method == "OPTIONS":
            return bool(request.user and request.user.is_authenticated)
        rule = rule_for(view, request.method or "")
        if rule is None:
            return False
        if rule.public:
            return True
        user = request.user
        if not isinstance(user, User) or not user.is_active or user.role not in rule.roles:
            return False
        if isinstance(request.auth, ApiToken):
            if rule.browser_only:
                return False
            return request.method in SAFE_METHODS or request.auth.can_write
        return True


def current(request: Request | Any) -> User:
    """The signed-in person. Only call it where the rule is not PUBLIC."""
    user = request.user
    if not isinstance(user, User):
        raise TypeError("This view has no signed-in person.")
    return user
