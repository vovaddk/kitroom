from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import time
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from rest_framework.test import APIClient

from kitroom.equipment import services as equipment
from kitroom.equipment.models import Asset, AssetModel, Assignment, Category, Location
from kitroom.people.models import Role, Site, User, WorkingHours
from kitroom.tickets import services as tickets
from kitroom.tickets.models import SlaPolicy, Ticket

PASSWORD = "a-long-test-password"
PROMISES = {"urgent": (30, 240), "high": (60, 480), "normal": (240, 1440), "low": (480, 2400)}


@dataclass
class World:
    """A small company. Tests add what they need."""

    site: Site
    shelf: Location
    desk: Location
    model: AssetModel
    manager: User
    second_manager: User
    technician: User
    second_technician: User
    auditor: User
    olena: User
    taras: User
    count: int = field(default=0)

    def person(self, name: str, role: str = Role.EMPLOYEE, **more: Any) -> User:
        address = f"{name.lower().replace(' ', '.')}@example.com"
        return User.objects.create_user(
            address, PASSWORD, full_name=name, role=role, site=self.site, **more
        )

    def asset(self, **more: Any) -> Asset:
        self.count += 1
        data = {
            "tag": f"KR-{self.count:04}",
            "serial": f"SN{self.count:06}",
            "model": self.model,
            "location": self.shelf,
            **more,
        }
        return equipment.register(self.technician, data)

    def offer(self, holder: User, *assets: Asset) -> Assignment:
        things = assets or (self.asset(),)
        return equipment.issue(
            self.technician, holder_id=holder.pk, asset_ids=[one.pk for one in things]
        )[0]

    def give(self, holder: User, *assets: Asset) -> Assignment:
        offered = self.offer(holder, *assets)
        return equipment.confirm(holder, [offered.pk])[0]

    def ticket(self, requester: User, **more: Any) -> Ticket:
        data = {"kind": "problem", "title": "The screen flickers", "description": "Since Monday"}
        return tickets.open_ticket(requester, requester=requester, data={**data, **more})


def build_world() -> World:
    for priority, (response, resolve) in PROMISES.items():
        SlaPolicy.objects.update_or_create(
            priority=priority,
            defaults={"response_minutes": response, "resolve_minutes": resolve},
        )
    site = Site.objects.create(name="Kyiv", timezone="Europe/Kyiv")
    WorkingHours.objects.bulk_create(
        WorkingHours(site=site, weekday=day, opens=time(9), closes=time(18)) for day in range(5)
    )
    category = Category.objects.create(name="Laptop")

    def person(name: str, role: str) -> User:
        address = f"{name.lower().replace(' ', '.')}@example.com"
        return User.objects.create_user(address, PASSWORD, full_name=name, role=role, site=site)

    return World(
        site=site,
        shelf=Location.objects.create(site=site, name="Storeroom"),
        desk=Location.objects.create(site=site, name="Room 204"),
        model=AssetModel.objects.create(
            category=category, manufacturer="Dell", name="Latitude 5450"
        ),
        manager=person("Maria Manager", Role.MANAGER),
        second_manager=person("Mark Manager", Role.MANAGER),
        technician=person("Tim Technician", Role.TECHNICIAN),
        second_technician=person("Tina Technician", Role.TECHNICIAN),
        auditor=person("Ada Auditor", Role.AUDITOR),
        olena=person("Olena Employee", Role.EMPLOYEE),
        taras=person("Taras Employee", Role.EMPLOYEE),
    )


@pytest.fixture(autouse=True)
def _empty_cache() -> None:
    cache.clear()


@pytest.fixture
def world(db: None) -> World:
    return build_world()


@pytest.fixture
def committed_world(transactional_db: None) -> Iterator[World]:
    """Really committed rows, for tests with several connections.

    Django empties the tables afterwards with TRUNCATE, which the history refuses. Only this
    fixture, as the owner of the test database, may switch that rule off for a moment.
    """
    _truncate_rules("ENABLE")
    yield build_world()
    _truncate_rules("DISABLE")


def _truncate_rules(switch: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT tgrelid::regclass::text, tgname FROM pg_trigger "
            "WHERE tgname LIKE '%no\\_truncate' AND NOT tgisinternal"
        )
        for table, trigger in cursor.fetchall():
            cursor.execute(f"ALTER TABLE {table} {switch} TRIGGER {trigger}")


def client_for(user: User | None) -> APIClient:
    client = APIClient()
    if user is not None:
        client.force_login(user)
    return client
