"""The SQL lives in a file of its own, where an editor understands it."""

from pathlib import Path

from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "triggers.sql").read_text(encoding="utf-8")

UNDO = """
DROP FUNCTION IF EXISTS kitroom_apply_movement() CASCADE;
DROP FUNCTION IF EXISTS kitroom_guard_asset() CASCADE;
DROP FUNCTION IF EXISTS kitroom_asset_has_history() CASCADE;
DROP FUNCTION IF EXISTS kitroom_new_asset_is_blank() CASCADE;
DROP FUNCTION IF EXISTS kitroom_append_only() CASCADE;
DROP FUNCTION IF EXISTS kitroom_guard_assignment() CASCADE;
DROP FUNCTION IF EXISTS kitroom_paper_matches_asset() CASCADE;
"""


class Migration(migrations.Migration):
    dependencies = [("equipment", "0002_initial")]

    operations = [migrations.RunSQL(SQL, UNDO)]
