"""The invented company Halda Works, with ten months of history.

Everything goes through the same services as real work, with a clock that starts in the past, so
the demo data obeys every rule and its history can be checked like any other.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone

from kitroom.core.demo import texts
from kitroom.core.models import OutboxEmail
from kitroom.equipment import services as equipment
from kitroom.equipment.models import Asset, AssetModel, AssetState, Assignment, Category, Location
from kitroom.leaving import services as leaving
from kitroom.people.models import Holiday, Role, Site, User, WorkingHours
from kitroom.stocktakes import services as stocktakes
from kitroom.tickets import services as tickets
from kitroom.tickets.models import Ticket

PASSWORD = "demo-kitroom-2026"  # noqa: S105 - public, only for invented people
DOMAIN = "halda.example"


class Clock:
    def __init__(self, start: datetime) -> None:
        self.moment = start

    def now(self) -> datetime:
        return self.moment

    def to(self, moment: datetime) -> None:
        self.moment = max(self.moment, moment)

    def minutes(self, amount: int) -> None:
        self.moment += timedelta(minutes=amount)


@contextmanager
def running(clock: Clock) -> Iterator[None]:
    with patch.object(timezone, "now", clock.now):
        yield


class Demo:
    def __init__(self, today: datetime, seed: int = 7) -> None:
        self.random = random.Random(seed)
        self.today = today
        self.start = today - timedelta(days=300)
        self.clock = Clock(self.start)
        self.people: list[User] = []
        self.serial = 0

    def build(self) -> None:
        with transaction.atomic(), running(self.clock):
            self._company()
            self._equipment()
            self._months()
            self._last_days()
            # Letters about the past would only confuse whoever starts the worker.
            OutboxEmail.objects.all().delete()

    # --- The company ---------------------------------------------------------------------------

    def _company(self) -> None:
        kyiv = Site.objects.create(name="Kyiv", timezone="Europe/Kyiv")
        lisbon = Site.objects.create(name="Lisbon", timezone="Europe/Lisbon")
        for site in (kyiv, lisbon):
            WorkingHours.objects.bulk_create(
                WorkingHours(site=site, weekday=day, opens=time(9), closes=time(18))
                for day in range(5)
            )
        year = self.today.year
        for when, name in (
            (date(year, 8, 24), "Independence Day"),
            (date(year, 12, 25), "Christmas"),
        ):
            Holiday.objects.create(site=kyiv, date=when, name=name)
        Holiday.objects.create(site=lisbon, date=date(year, 12, 25), name="Natal")
        self.kyiv, self.lisbon = kyiv, lisbon
        self.stores = {
            kyiv.pk: Location.objects.create(site=kyiv, name="Storeroom"),
            lisbon.pk: Location.objects.create(site=lisbon, name="IT cabinet"),
        }
        self.places = [
            Location.objects.create(site=kyiv, name=name)
            for name in ("Open space, floor 2", "Meeting room Dnipro", "Reception")
        ]
        self.places.append(Location.objects.create(site=lisbon, name="Open space"))

        # One slow hash for everybody instead of one for each person.
        password = make_password(PASSWORD)

        def person(name: str, title: str, department: str, **more: object) -> User:
            address = f"{'.'.join(name.lower().split())}@{DOMAIN}"
            data = {"site": kyiv, "language": "en", **more}
            return User.objects.create(
                email=str(data.pop("email", address)),
                password=password,
                full_name=name,
                job_title=title,
                department=department,
                **data,
            )

        def account(name: str) -> str:
            return f"{name}@{DOMAIN}"

        self.manager = person(
            "Iryna Koval", "Head of IT", "IT", role=Role.MANAGER, email=account("manager")
        )
        self.technician = person(
            "Marko Lys", "IT specialist", "IT", role=Role.TECHNICIAN, email=account("technician")
        )
        self.second = person(
            "Sofia Duarte", "IT specialist", "IT", role=Role.TECHNICIAN, site=lisbon
        )
        person(
            "Hanna Berg", "Internal auditor", "Finance", role=Role.AUDITOR, email=account("auditor")
        )
        self.employee = person(
            "Olena Savchuk", "Product designer", "Design", email=account("employee")
        )
        self.people = [self.employee]
        for index, name in enumerate(texts.NAMES):
            department, title = texts.JOBS[index % len(texts.JOBS)]
            site = lisbon if index % 5 == 4 else kyiv
            language = "uk" if site == kyiv and index % 2 else "en"
            self.people.append(person(name, title, department, site=site, language=language))

    # --- Equipment -----------------------------------------------------------------------------

    def _register(self, model: AssetModel, site: Site, bought: date, years: int) -> Asset:
        self.serial += 1
        letters = "".join(self.random.choices("ABCDEFGHJKLMNPRSTUVWXYZ23456789", k=8))
        return equipment.register(
            self.technician,
            {
                "tag": f"HW-{self.serial:05}",
                "serial": letters,
                "model": model,
                "location": self.stores[site.pk],
                "purchased_on": bought,
                "warranty_until": bought + timedelta(days=365 * years),
                "notes": "",
            },
        )

    def _equipment(self) -> None:
        self.stock: dict[str, list[Asset]] = {}
        for category_name, manufacturer, name, count, years in texts.MODELS:
            category, _ = Category.objects.get_or_create(name=category_name)
            model = AssetModel.objects.create(
                category=category, manufacturer=manufacturer, name=name
            )
            for number in range(count):
                site = self.lisbon if number % 5 == 4 else self.kyiv
                # Bought in batches over the last three years.
                age = self.random.choice([80, 200, 420, 700, 760, 1060])
                asset = self._register(model, site, self.today.date() - timedelta(days=age), years)
                self.stock.setdefault(category_name, []).append(asset)
        for items in self.stock.values():
            self.random.shuffle(items)

    def _take(self, category: str, site_id: int) -> Asset | None:
        for asset in self.stock.get(category, []):
            if asset.state == AssetState.IN_STOCK and asset.location.site_id == site_id:
                self.stock[category].remove(asset)
                return asset
        return None

    def _it_for(self, person: User) -> User:
        return self.second if person.site_id == self.lisbon.pk else self.technician

    def _hand_over(self, person: User, categories: list[str], *, confirm: bool = True) -> None:
        assets = [asset for name in categories if (asset := self._take(name, person.site_id))]
        if not assets:
            return
        offered = equipment.issue(
            self._it_for(person), holder_id=person.pk, asset_ids=[one.pk for one in assets]
        )
        if confirm:
            self.clock.minutes(self.random.randint(3, 240))
            equipment.confirm(person, [one.pk for one in offered])

    # --- History -------------------------------------------------------------------------------

    def _work_moment(self, day: int) -> datetime:
        moment = self.start + timedelta(days=day)
        while moment.astimezone(ZoneInfo("Europe/Kyiv")).weekday() > 4:
            moment += timedelta(days=1)
        return moment.replace(
            hour=self.random.randint(8, 14), minute=self.random.randint(0, 59), tzinfo=UTC
        )

    def _months(self) -> None:
        plan: list[tuple[int, str, int]] = []
        for index in range(len(self.people)):
            plan.append((2 + index * 2, "join", index))
        for number in range(110):
            plan.append((self.random.randint(110, 285), "ticket", number))
        for number in range(14):
            plan.append((self.random.randint(140, 280), "return", number))
        for day, what, number in sorted(plan):
            self.clock.to(self._work_moment(day))
            if what == "join":
                kit = ["Laptop", "Monitor", "Headset"]
                kit += ["Phone"] if number % 3 == 0 else ["Dock"]
                self._hand_over(self.people[number], kit)
            elif what == "ticket":
                self._old_ticket(number)
            else:
                self._returned(number)

    def _returned(self, number: int) -> None:
        papers = list(
            Assignment.objects.filter(status="active", asset__model__category__name="Headset")
            .select_related("holder")
            .order_by("pk")
        )
        paper = papers[self.random.randrange(len(papers))]
        damaged = number % 3 == 0
        equipment.start_return(paper.holder, paper.pk, "")
        self.clock.minutes(self.random.randint(10, 600))
        equipment.receive(
            self._it_for(paper.holder),
            paper.pk,
            condition="damaged" if damaged else "good",
            location=self.stores[paper.holder.site_id],
            note="The left speaker is silent" if damaged else "",
        )

    def _old_ticket(self, number: int) -> None:
        person = self.people[self.random.randrange(len(self.people))]
        ticket, story = self._open_ticket(person, number)
        helper = self._it_for(person)
        self.clock.minutes(self.random.randint(5, 180))
        tickets.move(helper, ticket.pk, "in_progress")
        if number % 4 == 0:
            tickets.comment(helper, ticket.pk, body=story["note"], internal=True)
        tickets.comment(helper, ticket.pk, body=story["answer"])
        self.clock.minutes(self.random.randint(30, 900))
        tickets.move(helper, ticket.pk, "resolved")
        self.clock.minutes(self.random.randint(30, 900))
        tickets.move(person, ticket.pk, "closed")

    def _open_ticket(
        self, person: User, number: int, priority: str | None = None
    ) -> tuple[Ticket, dict[str, str]]:
        story = texts.STORIES[number % len(texts.STORIES)]
        asset = None
        if story["about"]:
            paper = (
                Assignment.objects.filter(
                    holder=person, status="active", asset__model__category__name=story["about"]
                )
                .select_related("asset")
                .first()
            )
            asset = paper.asset if paper else None
        ticket = tickets.open_ticket(
            person,
            requester=person,
            data={
                "kind": story["kind"],
                "title": story["title"],
                "description": story["text"],
                "priority": priority or self.random.choice(["low", "normal", "normal", "high"]),
                "asset": asset,
            },
        )
        return ticket, story

    # --- What is going on right now ------------------------------------------------------------

    def _last_days(self) -> None:
        def ago(days: float) -> None:
            self.clock.to(self.today - timedelta(days=days))

        ago(12)
        count = stocktakes.start(
            self.technician, {"site": self.kyiv, "location": self.stores[self.kyiv.pk]}
        )
        codes = list(count.items.values_list("code", flat=True))
        for code in codes[:-2]:
            self.clock.minutes(1)
            stocktakes.scan(self.technician, count.pk, code)
        stranger = Asset.objects.filter(state="issued", location__site=self.kyiv).first()
        if stranger:
            stocktakes.scan(self.technician, count.pk, stranger.tag)
        stocktakes.scan(self.technician, count.pk, "OLD-LABEL-17")
        stocktakes.close(self.technician, count.pk)

        opened: list[tuple[Ticket, dict[str, str], User]] = []
        for number, (days, priority) in enumerate(
            [
                (9, "high"),
                (7, "normal"),
                (6, "low"),
                (4, "high"),
                (3, "normal"),
                (2, "normal"),
                (1.2, "low"),
                (1, "high"),
            ]
        ):
            ago(days)
            person = self.people[1 + number * 5]
            ticket, story = self._open_ticket(person, number + 3, priority)
            opened.append((ticket, story, person))
        ago(0.9)
        for ticket, story, person in opened[:4]:
            tickets.move(self._it_for(person), ticket.pk, "in_progress")
            tickets.comment(self._it_for(person), ticket.pk, body=story["answer"])
        waiting = opened[2][0]
        tickets.move(self.technician, waiting.pk, "waiting", "Which room are you in?")

        mine, _ = self._open_ticket(self.employee, 0, "high")
        tickets.attach_to_ticket(
            self.employee,
            mine.pk,
            [SimpleUploadedFile("what I see.txt", b"External display: not detected\n")],
        )
        self.clock.minutes(20)
        tickets.move(self.technician, mine.pk, "in_progress")
        tickets.comment(
            self.technician,
            mine.pk,
            body="Third dock of this batch in a month. Check the warranty before buying new ones.",
            internal=True,
        )
        tickets.comment(
            self.technician,
            mine.pk,
            body="Please try the other USB-C port. I am bringing a spare dock at two.",
        )
        self._hand_over(self.employee, ["Dock"], confirm=False)
        for person in self.people[7:9]:
            self._hand_over(person, ["Phone"], confirm=False)

        received = Assignment.objects.filter(status="active", holder=self.people[4]).first()
        if received:
            equipment.receive(
                self._it_for(self.people[4]),
                received.pk,
                condition="good",
                location=self.stores[self.people[4].site_id],
            )
        ago(0.5)
        for person, days in ((self.people[12], 6), (self.people[20], 17)):
            leaving.start(
                self.manager,
                person_id=person.pk,
                last_day=self.today.date() + timedelta(days=days),
                note="The laptop goes to the next person in the team",
            )
        paper = Assignment.objects.filter(status="active", holder=self.people[12]).first()
        if paper:
            equipment.start_return(self.people[12], paper.pk, "In my locker, number 14")
        ago(0.1)
        count = stocktakes.start(
            self.second, {"site": self.lisbon, "location": self.stores[self.lisbon.pk]}
        )
        for code in list(count.items.values_list("code", flat=True))[:9]:
            self.clock.minutes(1)
            stocktakes.scan(self.second, count.pk, code)
