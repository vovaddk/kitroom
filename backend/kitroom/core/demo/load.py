"""A big invented data set for speed measurements.

Written as plain SQL because it makes hundreds of thousands of rows. The triggers and the
constraints still check each of them.
"""

from django.db import connection

PEOPLE = """
INSERT INTO people_user (email, full_name, job_title, department, site_id, role, language,
                         is_active, access_version, created_at, password)
SELECT 'load' || n || '@halda.example',
       (ARRAY['Adam','Bella','Carlo','Dana','Emil','Flora','Gleb','Hugo','Irma','Jana'])[1 + n % 10]
       || ' ' ||
       (ARRAY['Abrams','Brandt','Castro','Dovhan','Egli','Franko','Gomes','Hlushko']
       )[1 + n / 10 % 8]
       || ' ' || n,
       'Specialist', 'Department ' || n % 12, (SELECT min(id) FROM people_site), 'employee', 'en',
       true, 1, now() - interval '3 years', '!'
  FROM generate_series(1, %(people)s) n
"""

ASSETS = """
WITH models AS (SELECT array_agg(id ORDER BY id) ids FROM equipment_assetmodel)
INSERT INTO equipment_asset (tag, serial, model_id, purchased_on, warranty_until, notes,
                             created_at, state, location_id, last_seq)
SELECT 'LD-' || lpad(n::text, 6, '0'), 'SN' || upper(substr(md5(n::text), 1, 10)),
       ids[1 + n % array_length(ids, 1)],
       current_date - n % 1400, current_date - n % 1400 + 1095, '',
       now() - interval '3 years', 'new', (SELECT min(id) FROM equipment_location), 0
  FROM generate_series(1, %(assets)s) n, models
"""

# Who holds what: an earlier hand-over for every second thing, a present one for seven of ten.
PAPERS = """
CREATE TEMPORARY TABLE load_paper ON COMMIT DROP AS
WITH people AS (
    SELECT array_agg(id ORDER BY id) ids FROM people_user WHERE email LIKE 'load%%'
), numbered AS (
    SELECT id, row_number() OVER (ORDER BY id) n FROM equipment_asset WHERE tag LIKE 'LD-%%'
)
SELECT a.id asset_id, a.n, part.closed,
       ids[1 + ((a.n * 7 + part.closed::int * 13) %% array_length(ids, 1))::int] holder_id,
       now() - CASE WHEN part.closed THEN interval '700 days' ELSE interval '300 days' END
             + (a.n %% 250) * interval '1 day' AS issued_at
  FROM numbered a, people, (VALUES (true), (false)) part(closed)
 WHERE CASE WHEN part.closed THEN a.n %% 2 = 0 ELSE a.n %% 10 < 7 END
"""

ASSIGNMENTS = """
INSERT INTO equipment_assignment (asset_id, holder_id, status, issued_by_id, issued_at, issue_note,
    confirmed_at, holder_returned_at, received_at, received_by_id, condition, return_location_id,
    return_note, unsigned_reason, closed_at, closed_by_id, close_note)
SELECT asset_id, holder_id, CASE WHEN closed THEN 'returned' ELSE 'active' END, %(actor)s,
       issued_at, '', issued_at + interval '1 hour',
       CASE WHEN closed THEN issued_at + interval '90 days' END,
       CASE WHEN closed THEN issued_at + interval '91 days' END,
       CASE WHEN closed THEN %(actor)s::bigint END, CASE WHEN closed THEN 'good' ELSE '' END,
       NULL, '', '', CASE WHEN closed THEN issued_at + interval '91 days' END,
       CASE WHEN closed THEN %(actor)s::bigint END, ''
  FROM load_paper ORDER BY issued_at
"""

MOVEMENTS = """
INSERT INTO equipment_movement (asset_id, seq, kind, from_state, to_state, from_holder_id,
    to_holder_id, from_location_id, to_location_id, assignment_id, actor_id, note, changes,
    created_at)
SELECT asset_id, row_number() OVER (PARTITION BY asset_id ORDER BY closed DESC, step), kind,
       from_state, to_state, from_holder, to_holder, place, place, assignment_id, actor, '',
       '{}', moment
  FROM (
    SELECT id asset_id, true closed, 0 step, 'registered' kind, 'new' from_state,
           'in_stock' to_state, NULL::bigint from_holder, NULL::bigint to_holder,
           location_id place, NULL::bigint assignment_id, %(actor)s::bigint actor,
           created_at moment
      FROM equipment_asset WHERE tag LIKE 'LD-%%'
    UNION ALL
    SELECT p.asset_id, p.closed_at IS NOT NULL, s.step, s.kind, s.from_state, s.to_state,
           CASE WHEN s.held_before THEN p.holder_id END,
           CASE WHEN s.held_after THEN p.holder_id END,
           a.location_id, p.id, CASE WHEN s.step IN (2, 3) THEN p.holder_id ELSE %(actor)s END,
           p.issued_at + s.step * interval '1 hour'
      FROM equipment_assignment p
      JOIN equipment_asset a ON a.id = p.asset_id AND a.tag LIKE 'LD-%%'
      JOIN (VALUES (1, 'offered', 'in_stock', 'awaiting', false, false),
                   (2, 'confirmed', 'awaiting', 'issued', false, true),
                   (3, 'return_started', 'issued', 'returning', true, true),
                   (4, 'returned', 'returning', 'in_stock', true, false)
           ) s(step, kind, from_state, to_state, held_before, held_after)
        ON s.step <= 2 OR p.closed_at IS NOT NULL
  ) steps
 ORDER BY 1, 2
"""

TICKETS = """
INSERT INTO tickets_ticket (requester_id, assignee_id, kind, title, description, asset_id, priority,
    status, created_at, response_due, resolve_due, first_response_at, paused_for, resolved_at,
    closed_at)
SELECT holder_id, %(actor)s, 'problem',
       (ARRAY['Battery is weak','Screen flickers','No sound in calls','Keyboard is stuck',
              'Does not wake up'])[1 + (row % 5)::int] || ', case ' || row,
       'It started this week.', asset_id,
       (ARRAY['low','normal','high','urgent'])[1 + (row % 4)::int],
       CASE WHEN row > %(tickets)s - 400 THEN 'in_progress' ELSE 'closed' END,
       made, made + interval '4 hours', made + interval '3 days', made + interval '1 hour',
       interval '0', CASE WHEN row <= %(tickets)s - 400 THEN made + interval '1 day' END,
       CASE WHEN row <= %(tickets)s - 400 THEN made + interval '2 days' END
  FROM (
    SELECT p.*, n AS row, now() - (%(tickets)s - n) * interval '25 minutes' - interval '1 day' made
      FROM generate_series(1, %(tickets)s) n
      JOIN (SELECT asset_id, holder_id, row_number() OVER (ORDER BY issued_at, asset_id) pos
              FROM load_paper) p
        ON p.pos = 1 + (n * 31) % (SELECT count(*) FROM load_paper)
  ) rows ORDER BY row
"""

COMMENTS = """
INSERT INTO tickets_comment (ticket_id, author_id, body, internal, created_at)
SELECT t.id, %(actor)s, 'Looking at it.', part = 2, t.created_at + part * interval '1 hour'
  FROM tickets_ticket t, generate_series(1, 2) part WHERE t.title LIKE '%%, case %%'
"""


SEARCH_INDEXES = """
SELECT indexname, indexdef FROM pg_indexes
 WHERE schemaname = 'public' AND tablename = 'equipment_asset' AND indexdef LIKE '%USING gin%'
"""


def fill(actor: int, *, people: int, assets: int, tickets: int) -> None:
    values = {"actor": actor, "people": people, "assets": assets, "tickets": tickets}
    with connection.cursor() as cursor:
        # Text search indexes are slow to change row by row and quick to build at the end.
        cursor.execute(SEARCH_INDEXES)
        indexes = cursor.fetchall()
        for name, _ in indexes:
            cursor.execute(f'DROP INDEX "{name}"')
        for sql in (PEOPLE, ASSETS, PAPERS, ASSIGNMENTS, MOVEMENTS, TICKETS, COMMENTS):
            cursor.execute(_escaped(sql), values)
            # Without fresh statistics the next statement would be planned for empty tables.
            cursor.execute("ANALYZE")
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        for _, definition in indexes:
            cursor.execute(definition)


def _escaped(sql: str) -> str:
    """Doubles each percent sign that is not part of a parameter or doubled already."""
    marker = "\0"
    return (
        sql.replace("%%", marker).replace("%(", "\1").replace("%", "%%")
        .replace("\1", "%(").replace(marker, "%%")
    )  # fmt: skip
