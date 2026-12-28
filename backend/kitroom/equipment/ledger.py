"""Checks that the present state of every thing follows from its history.

The triggers should make a difference impossible. This check does not trust them: it replays the
history in one query and would also find changes made with the triggers switched off.
"""

from dataclasses import dataclass

from django.db import connection

CHECK = """
WITH chain AS (
    SELECT asset_id, seq, from_state, from_holder_id, from_location_id,
           to_state, to_holder_id, to_location_id,
           lag(seq)            OVER w AS prev_seq,
           lag(to_state)       OVER w AS prev_state,
           lag(to_holder_id)   OVER w AS prev_holder,
           lag(to_location_id) OVER w AS prev_location,
           lead(seq)           OVER w AS next_seq
      FROM equipment_movement
     WHERE %(asset)s::bigint IS NULL OR asset_id = %(asset)s
    WINDOW w AS (PARTITION BY asset_id ORDER BY seq)
), broken AS (
    SELECT asset_id, 'gap' AS problem FROM chain
     WHERE seq <> coalesce(prev_seq, 0) + 1
    UNION
    SELECT asset_id, 'jump' FROM chain
     WHERE prev_seq IS NOT NULL
       AND (from_state, from_holder_id, from_location_id)
           IS DISTINCT FROM (prev_state, prev_holder, prev_location)
    UNION
    SELECT a.id, 'state' FROM equipment_asset a
      LEFT JOIN chain c ON c.asset_id = a.id AND c.next_seq IS NULL
     WHERE (%(asset)s::bigint IS NULL OR a.id = %(asset)s)
       AND (a.state, a.holder_id, a.location_id, a.last_seq)
           IS DISTINCT FROM (c.to_state, c.to_holder_id, c.to_location_id, c.seq)
    UNION
    SELECT a.id, 'assignment' FROM equipment_asset a
      LEFT JOIN equipment_assignment s
             ON s.asset_id = a.id AND s.status IN ('pending', 'active', 'returning')
     WHERE (%(asset)s::bigint IS NULL OR a.id = %(asset)s)
       AND (CASE a.state WHEN 'awaiting' THEN 'pending' WHEN 'issued' THEN 'active'
                         WHEN 'returning' THEN 'returning' END IS DISTINCT FROM s.status
            OR (a.holder_id IS NOT NULL AND a.holder_id IS DISTINCT FROM s.holder_id))
)
SELECT a.id, a.tag, b.problem FROM broken b JOIN equipment_asset a ON a.id = b.asset_id
 ORDER BY a.tag, b.problem LIMIT 200
"""


@dataclass(frozen=True)
class Difference:
    asset_id: int
    tag: str
    problem: str


def differences(asset_id: int | None = None) -> list[Difference]:
    with connection.cursor() as cursor:
        cursor.execute(CHECK, {"asset": asset_id})
        return [Difference(*row) for row in cursor.fetchall()]
