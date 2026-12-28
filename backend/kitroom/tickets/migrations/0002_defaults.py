"""Starting promises, and the ticket history that is only added to."""

from django.db import migrations

# Minutes of working time: first answer, solution.
DEFAULTS = {"urgent": (30, 240), "high": (60, 480), "normal": (240, 1440), "low": (480, 2400)}

SQL = """
CREATE TRIGGER ticket_event_append_only BEFORE UPDATE OR DELETE ON tickets_ticketevent
    FOR EACH ROW EXECUTE FUNCTION kitroom_append_only();
CREATE TRIGGER comment_append_only BEFORE UPDATE OR DELETE ON tickets_comment
    FOR EACH ROW EXECUTE FUNCTION kitroom_append_only();
CREATE TRIGGER access_event_append_only BEFORE UPDATE OR DELETE ON people_accessevent
    FOR EACH ROW EXECUTE FUNCTION kitroom_append_only();
CREATE TRIGGER ticket_event_no_truncate BEFORE TRUNCATE ON tickets_ticketevent
    FOR EACH STATEMENT EXECUTE FUNCTION kitroom_append_only();
CREATE TRIGGER comment_no_truncate BEFORE TRUNCATE ON tickets_comment
    FOR EACH STATEMENT EXECUTE FUNCTION kitroom_append_only();
CREATE TRIGGER access_event_no_truncate BEFORE TRUNCATE ON people_accessevent
    FOR EACH STATEMENT EXECUTE FUNCTION kitroom_append_only();
"""

UNDO = """
DROP TRIGGER IF EXISTS ticket_event_append_only ON tickets_ticketevent;
DROP TRIGGER IF EXISTS comment_append_only ON tickets_comment;
DROP TRIGGER IF EXISTS access_event_append_only ON people_accessevent;
DROP TRIGGER IF EXISTS ticket_event_no_truncate ON tickets_ticketevent;
DROP TRIGGER IF EXISTS comment_no_truncate ON tickets_comment;
DROP TRIGGER IF EXISTS access_event_no_truncate ON people_accessevent;
"""


def add_defaults(apps, schema_editor):
    policy = apps.get_model("tickets", "SlaPolicy")
    for priority, (response, resolve) in DEFAULTS.items():
        policy.objects.get_or_create(
            priority=priority,
            defaults={"response_minutes": response, "resolve_minutes": resolve},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("tickets", "0001_initial"),
        ("equipment", "0003_triggers"),
        ("people", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(add_defaults, migrations.RunPython.noop),
        migrations.RunSQL(SQL, UNDO),
    ]
