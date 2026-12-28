"""Working time of one office, as pure functions.

Hours are kept in local time ("09:00 to 18:00 in Kyiv") and converted to UTC day by day, so days
when the clock changes are counted by what really passed.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from kitroom.people.models import Site

# A calendar that is closed for longer than this is a mistake, not a plan.
HORIZON_DAYS = 1100


class NoWorkingTimeError(Exception):
    """The office has no working hours in the next three years."""


@dataclass(frozen=True)
class WorkCalendar:
    zone: ZoneInfo
    hours: Mapping[int, tuple[time, time]]
    holidays: frozenset[date] = frozenset()

    def _windows(self, start: datetime) -> Iterator[tuple[datetime, datetime]]:
        """Open periods in UTC that end after `start`, the first one cut to begin there."""
        day = start.astimezone(self.zone).date()
        for offset in range(HORIZON_DAYS):
            today = day + timedelta(days=offset)
            if today in self.holidays or today.weekday() not in self.hours:
                continue
            opens, closes = self.hours[today.weekday()]
            begin = datetime.combine(today, opens, self.zone).astimezone(UTC)
            end = datetime.combine(today, closes, self.zone).astimezone(UTC)
            if end > start:
                yield max(begin, start), end

    def add(self, start: datetime, amount: timedelta) -> datetime:
        """The moment when `amount` of working time has passed since `start`."""
        left = amount
        for begin, end in self._windows(start.astimezone(UTC)):
            if end - begin >= left:
                return begin + left
            left -= end - begin
        raise NoWorkingTimeError

    def between(self, start: datetime, end: datetime) -> timedelta:
        """Working time from `start` to `end`; zero if `end` is not later."""
        total = timedelta()
        if end <= start:
            return total
        stop = end.astimezone(UTC)
        for begin, closes in self._windows(start.astimezone(UTC)):
            if begin >= stop:
                break
            total += min(closes, stop) - begin
        return total


def calendar_of(site: Site) -> WorkCalendar:
    return WorkCalendar(
        zone=ZoneInfo(site.timezone),
        hours={row.weekday: (row.opens, row.closes) for row in site.hours.all()},
        holidays=frozenset(site.holidays.values_list("date", flat=True)),
    )
