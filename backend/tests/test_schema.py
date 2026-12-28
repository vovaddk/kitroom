"""The committed `openapi.yaml` is what the interface gets its types from."""

import re
import warnings
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import yaml
from django.conf import settings
from django.db import transaction
from drf_spectacular.drainage import GENERATOR_STATS
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.renderers import OpenApiYamlRenderer
from drf_spectacular.validation import validate_schema
from jsonschema import Draft202012Validator, FormatChecker

from tests.test_access_matrix import MATRIX, Stage, call, operations, roles, set_stage

FILE = Path(settings.BACKEND_DIR) / "openapi.yaml"


def test_the_committed_schema_is_current() -> None:
    GENERATOR_STATS.reset()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        schema = SchemaGenerator().get_schema(request=None, public=True)  # type: ignore[no-untyped-call]
    assert not GENERATOR_STATS, "drf-spectacular had to guess"
    validate_schema(schema)  # type: ignore[no-untyped-call]
    text = OpenApiYamlRenderer().render(schema, renderer_context={}).decode()  # type: ignore[no-untyped-call]
    assert text == FILE.read_text(encoding="utf-8"), (
        "Run: uv run python manage.py spectacular --file openapi.yaml, "
        "then in frontend: npm run api:types"
    )
    described = {
        (method.upper(), path)
        for path, item in schema["paths"].items()
        for method in item
        if method != "parameters"
    }
    assert len(described) == len(set(operations()))


def test_there_are_no_missing_migrations(db: None) -> None:
    from django.core.management import call_command

    call_command("makemigrations", "--check", "--dry-run", verbosity=0)


def _shape(path: str) -> str:
    return re.sub(r"\{\w+\}", "{}", path)


@cache
def _described() -> tuple[dict[str, Any], dict[tuple[str, str], Any]]:
    document = yaml.safe_load(FILE.read_text(encoding="utf-8"))
    answers = {
        (method.upper(), _shape(path)): operation["responses"]
        for path, item in document["paths"].items()
        for method, operation in item.items()
    }
    return document["components"], answers


@pytest.fixture
def stage(db: None) -> Stage:
    return set_stage()


@pytest.mark.parametrize("key", list(MATRIX), ids=" ".join)
def test_real_answers_fit_the_schema(stage: Stage, key: tuple[str, str]) -> None:
    """The generated types are only worth something if the server really answers like that."""
    components, answers = _described()
    described = answers[key[0], _shape(key[1])]
    for letter, user in roles(stage.world).items():
        with transaction.atomic():
            response = call(stage, stage.own, user, key)
            transaction.set_rollback(True)
        if response.get("Content-Type") != "application/json":
            continue
        answer = described.get(str(response.status_code), described["default"])
        schema = answer["content"]["application/json"]["schema"]
        validator = Draft202012Validator(
            {**schema, "components": components}, format_checker=FormatChecker()
        )
        problems = [f"{e.json_path}: {e.message}" for e in validator.iter_errors(response.json())]
        assert not problems, f"{letter} {response.status_code}: {problems[:3]}"
