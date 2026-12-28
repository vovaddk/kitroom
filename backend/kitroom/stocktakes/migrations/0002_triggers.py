"""The SQL lives in a file of its own, where an editor understands it."""

from pathlib import Path

from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "triggers.sql").read_text(encoding="utf-8")

UNDO = """
DROP TRIGGER IF EXISTS stocktake_no_truncate ON stocktakes_stocktake;
DROP TRIGGER IF EXISTS stocktake_item_no_truncate ON stocktakes_stocktakeitem;
DROP FUNCTION IF EXISTS kitroom_guard_stocktake() CASCADE;
DROP FUNCTION IF EXISTS kitroom_guard_stocktake_item() CASCADE;
"""


class Migration(migrations.Migration):
    dependencies = [("stocktakes", "0001_initial"), ("equipment", "0003_triggers")]

    operations = [migrations.RunSQL(SQL, UNDO)]
