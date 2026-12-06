"""自动更换的日期计算与展示。"""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta

from .styles import INTERVAL_LABELS

WEEKDAYS_CN = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


def _local_now() -> datetime:
    return datetime.now().astimezone()


def add_months(moment: datetime, months: int = 1) -> datetime:
    """按自然月推进；遇到 31 日自动落到目标月最后一天，且不引发后续漂移。"""
    month_index = moment.month - 1 + months
    year = moment.year + month_index // 12
    month = month_index % 12 + 1
    current_last = calendar.monthrange(moment.year, moment.month)[1]
    target_last = calendar.monthrange(year, month)[1]
    if moment.day == current_last:
        day = target_last
    else:
        day = min(moment.day, target_last)
    return moment.replace(year=year, month=month, day=day)


def next_occurrence(interval: str, now: datetime | None = None) -> datetime:
    if interval not in INTERVAL_LABELS:
        interval = "daily"
    moment = (now or _local_now()).replace(second=0, microsecond=0)
    if interval == "hourly":
        return moment + timedelta(hours=1)
    if interval == "daily":
        return moment + timedelta(days=1)
    if interval == "weekly":
        return moment + timedelta(weeks=1)
    if interval == "monthly":
        return add_months(moment, 1)
    return moment + timedelta(days=1)


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed


def is_due(next_change_at: str | None, now: datetime | None = None) -> bool:
    target = parse_datetime(next_change_at)
    if target is None:
        return False
    return target <= (now or _local_now())


def humanize_next(value: str | None, now: datetime | None = None) -> str:
    target = parse_datetime(value)
    if target is None:
        return "尚未安排"
    current = now or _local_now()
    if target <= current:
        return "即将更换"

    target_local = target.astimezone(current.tzinfo)
    day_delta = (target_local.date() - current.date()).days
    clock = target_local.strftime("%H:%M")
    if day_delta == 0:
        return f"今天 {clock}"
    if day_delta == 1:
        return f"明天 {clock}"
    if 1 < day_delta < 7:
        return f"{WEEKDAYS_CN[target_local.weekday()]} {clock}"
    if target_local.year == current.year:
        return f"{target_local.month} 月 {target_local.day} 日 {clock}"
    return f"{target_local.year} 年 {target_local.month} 月 {target_local.day} 日 {clock}"


def retry_at(minutes: int = 10, now: datetime | None = None) -> datetime:
    """自动更换失败后的重试时间，避免整整一个周期没有壁纸。"""
    return (now or _local_now()).replace(microsecond=0) + timedelta(minutes=minutes)
