"""One error format for the whole API: {"code", "detail", "fields", "meta"}.

The interface translates by `code`, so the English text in `detail` is only for people who read
the API by hand and for the log.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler


class DomainError(Exception):
    """A rule of the business was broken. The request itself was well formed."""

    def __init__(
        self, code: str, detail: str, *, status: int = 409, meta: Mapping[str, Any] | None = None
    ) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.status = status
        self.meta = dict(meta or {})


def _flatten(details: Any, path: str = "") -> dict[str, list[dict[str, str]]]:
    if isinstance(details, Mapping):
        if set(details) == {"message", "code"}:
            return {
                path or "non_field_errors": [
                    {"code": str(details["code"]), "detail": str(details["message"])}
                ]
            }
        nested: dict[str, list[dict[str, str]]] = {}
        for key, value in details.items():
            nested.update(_flatten(value, f"{path}.{key}" if path else str(key)))
        return nested
    if isinstance(details, Sequence) and not isinstance(details, str):
        merged: dict[str, list[dict[str, str]]] = {}
        for index, value in enumerate(details):
            is_leaf = isinstance(value, Mapping) and set(value) == {"message", "code"}
            for key, errors in _flatten(value, path if is_leaf else f"{path}.{index}").items():
                merged.setdefault(key, []).extend(errors)
        return merged
    return {path or "non_field_errors": [{"code": "invalid", "detail": str(details)}]}


def _body(code: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {"code": code, "detail": detail, "fields": {}, "meta": {}, **extra}


def handle(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, DomainError):
        # Services run inside their own atomic blocks, so there is nothing left to roll back here.
        return Response(_body(exc.code, exc.detail, meta=exc.meta), status=exc.status)
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied()

    response = exception_handler(exc, context)
    if response is None or not isinstance(exc, exceptions.APIException):
        return response
    if isinstance(exc, exceptions.ValidationError):
        response.data = _body(
            "invalid", "Some fields are not valid.", fields=_flatten(exc.get_full_details())
        )
        return response
    code = exc.get_codes()
    wait = getattr(exc, "wait", None)  # only `Throttled` has it
    meta = {"wait": int(wait)} if wait else {}
    response.data = _body(
        code if isinstance(code, str) else exc.default_code, str(exc.detail), meta=meta
    )
    return response
