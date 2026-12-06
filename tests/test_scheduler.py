from datetime import datetime, timedelta, timezone

from app.scheduler import (
    add_months,
    humanize_next,
    is_due,
    next_occurrence,
    parse_datetime,
)

TZ = timezone(timedelta(hours=8))


def dt(year, month, day, hour=9, minute=30):
    return datetime(year, month, day, hour, minute, tzinfo=TZ)


def test_hourly_rounds_seconds_down():
    now = dt(2026, 5, 20, 21, 37).replace(second=43, microsecond=500)
    assert next_occurrence("hourly", now) == dt(2026, 5, 20, 22, 37)


def test_daily_weekly():
    now = dt(2026, 5, 20)
    assert next_occurrence("daily", now) == dt(2026, 5, 21)
    assert next_occurrence("weekly", now) == dt(2026, 5, 27)


def test_monthly_regular_day():
    assert next_occurrence("monthly", dt(2026, 5, 10)) == dt(2026, 6, 10)


def test_monthly_end_of_month_does_not_drift():
    # 1 月 31 日 -> 2 月最后一天 -> 3 月 31 日（不会漂移到 28 日）
    jan = dt(2026, 1, 31)
    feb = add_months(jan)
    assert feb.day == 28
    assert add_months(feb).day == 31


def test_monthly_january_31_leap_year():
    assert add_months(dt(2028, 1, 31)).day == 29


def test_monthly_december_wraps_year():
    result = add_months(dt(2026, 12, 15))
    assert (result.year, result.month, result.day) == (2027, 1, 15)


def test_parse_and_due():
    target = dt(2026, 5, 20, 10)
    assert parse_datetime(target.isoformat()) == target
    assert is_due(target.isoformat(), dt(2026, 5, 20, 10))
    assert not is_due(target.isoformat(), dt(2026, 5, 20, 9, 59))
    assert not is_due("", dt(2026, 5, 20))
    assert not is_due("not-a-date", dt(2026, 5, 20))


def test_humanize():
    now = dt(2026, 5, 20, 9, 0)
    assert humanize_next(dt(2026, 5, 20, 18, 5).isoformat(), now) == "今天 18:05"
    assert humanize_next(dt(2026, 5, 21, 8, 0).isoformat(), now) == "明天 08:00"
    assert humanize_next(dt(2026, 5, 20, 8, 0).isoformat(), now) == "即将更换"
    assert "6 月 30 日" in humanize_next(dt(2026, 6, 30, 8, 0).isoformat(), now)
