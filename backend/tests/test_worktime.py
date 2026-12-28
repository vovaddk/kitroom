from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kitroom.tickets.worktime import NoWorkingTimeError, WorkCalendar

KYIV = ZoneInfo("Europe/Kyiv")
WEEK = {day: (time(9), time(18)) for day in range(5)}
OFFICE = WorkCalendar(KYIV, WEEK, frozenset({date(2026, 8, 24)}))


def kyiv(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=KYIV)  # type: ignore[misc, arg-type]


@pytest.mark.parametrize(
    ("start", "minutes", "expected"),
    [
        # inside one day
        (kyiv(2026, 12, 21, 10), 60, kyiv(2026, 12, 21, 11)),
        # exactly until closing time
        (kyiv(2026, 12, 21, 17), 60, kyiv(2026, 12, 21, 18)),
        # over the night
        (kyiv(2026, 12, 21, 17), 120, kyiv(2026, 12, 22, 10)),
        # Friday evening to Monday
        (kyiv(2026, 12, 18, 19), 30, kyiv(2026, 12, 21, 9, 30)),
        # before opening
        (kyiv(2026, 12, 21, 3), 30, kyiv(2026, 12, 21, 9, 30)),
        # Independence Day is a holiday (a Monday)
        (kyiv(2026, 8, 21, 17, 30), 60, kyiv(2026, 8, 25, 9, 30)),
        # The clock changes on the night to Sunday, 29 March: local hours stay local.
        (kyiv(2026, 3, 27, 17), 120, kyiv(2026, 3, 30, 10)),
    ],
)
def test_deadlines(start: datetime, minutes: int, expected: datetime) -> None:
    assert OFFICE.add(start, timedelta(minutes=minutes)) == expected


def test_a_day_with_a_clock_change_is_counted_by_real_time() -> None:
    around_the_clock = WorkCalendar(KYIV, {6: (time(0), time(23))})
    spring, autumn = date(2026, 3, 29), date(2026, 10, 25)
    for day, hours in ((spring, 22), (autumn, 24)):
        start = datetime.combine(day, time(0), KYIV)
        assert around_the_clock.between(start, start + timedelta(days=2)) == timedelta(hours=hours)


def test_each_office_has_its_own_clock() -> None:
    lisbon = WorkCalendar(ZoneInfo("Europe/Lisbon"), WEEK)
    start = datetime(2026, 12, 21, 7, 0, tzinfo=UTC)  # 9:00 in Kyiv, 7:00 in Lisbon
    hour = timedelta(hours=1)
    assert OFFICE.add(start, hour) == start + hour
    assert lisbon.add(start, hour) == start + 3 * hour


def test_an_office_that_never_opens() -> None:
    with pytest.raises(NoWorkingTimeError):
        WorkCalendar(KYIV, {}).add(kyiv(2026, 1, 1), timedelta(minutes=1))


START = datetime(2026, 1, 1, tzinfo=UTC)
moments = st.integers(0, 2 * 365 * 24 * 60).map(lambda minutes: START + timedelta(minutes=minutes))
amounts = st.integers(1, 6000).map(lambda minutes: timedelta(minutes=minutes))


@given(moments, amounts)
def test_between_is_the_opposite_of_add(start: datetime, amount: timedelta) -> None:
    assert OFFICE.between(start, OFFICE.add(start, amount)) == amount


@given(moments, amounts, amounts)
def test_time_can_be_added_in_two_steps(
    start: datetime, first: timedelta, second: timedelta
) -> None:
    assert OFFICE.add(OFFICE.add(start, first), second) == OFFICE.add(start, first + second)


@given(moments, amounts)
def test_a_deadline_is_always_in_working_time(start: datetime, amount: timedelta) -> None:
    due = OFFICE.add(start, amount).astimezone(KYIV)
    assert due.weekday() < 5
    assert time(9) < due.time() <= time(18)
    assert due.date() not in OFFICE.holidays
