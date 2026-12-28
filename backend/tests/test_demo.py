"""The commands of the README that fill the database."""

from io import StringIO

from django.core.management import call_command
from django.db import connection

from kitroom.core.demo import DOMAIN, load
from kitroom.core.management.commands import benchmark
from kitroom.equipment import ledger
from kitroom.equipment.models import Asset
from kitroom.people.models import User


def test_the_demo_and_the_big_data_set_keep_the_rules(db: None, settings) -> None:  # type: ignore[no-untyped-def]
    settings.DEBUG = True
    settings.ALLOWED_HOSTS = ["localhost"]
    call_command("seed_demo", stdout=StringIO())
    manager = User.objects.get(email=f"manager@{DOMAIN}")
    before = Asset.objects.count()
    # The big set is written by plain SQL past the services, so only the database checks it.
    load.fill(manager.pk, people=20, assets=300, tickets=60)
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("SET CONSTRAINTS ALL DEFERRED")
    assert Asset.objects.count() == before + 300
    assert not ledger.differences()

    # Every address that the benchmark measures still answers.
    pages = [pair for pair in benchmark.STAFF if "page=400" not in pair[1]]
    command = benchmark.Command(stdout=StringIO())
    benchmark.STAFF, whole = pages, benchmark.STAFF
    try:
        command.report(manager, runs=1)
    finally:
        benchmark.STAFF = whole
