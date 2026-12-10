"""Vietnamese timezone (GMT+7) and standard dd/mm/yyyy, hh:mm:ss formatting utilities."""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))


def now_vn() -> datetime:
    """Return current timezone-aware datetime in GMT+7 (Asia/Ho_Chi_Minh)."""
    return datetime.now(VN_TZ)


def now_vn_naive() -> datetime:
    """Return naive datetime representing current GMT+7 wall clock for SQLite storage."""
    return now_vn().replace(tzinfo=None)


def to_vn(dt: datetime | None) -> datetime | None:
    """Convert any datetime (aware or naive VN) to timezone-aware GMT+7 datetime."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(VN_TZ)


def format_vn_datetime(dt: datetime | None) -> str:
    """Format datetime strictly as dd/mm/yyyy, hh:mm:ss (24h 00..23)."""
    vn_dt = to_vn(dt)
    if vn_dt is None:
        return ""
    return vn_dt.strftime("%d/%m/%Y, %H:%M:%S")


def format_vn_date(dt: datetime | None) -> str:
    """Format date strictly as dd/mm/yyyy."""
    vn_dt = to_vn(dt)
    if vn_dt is None:
        return ""
    return vn_dt.strftime("%d/%m/%Y")


def format_vn_month(dt: datetime | None) -> str:
    """Format month strictly as mm/yyyy."""
    vn_dt = to_vn(dt)
    if vn_dt is None:
        return ""
    return vn_dt.strftime("%m/%Y")


def month_start_vn_naive(ref: datetime | None = None) -> datetime:
    """Start of current month (00:00:00) in VN naive time."""
    vn_dt = to_vn(ref) or now_vn()
    return datetime(vn_dt.year, vn_dt.month, 1, 0, 0, 0)


def day_start_vn_naive(ref: datetime | None = None) -> datetime:
    """Start of current day (00:00:00) in VN naive time."""
    vn_dt = to_vn(ref) or now_vn()
    return datetime(vn_dt.year, vn_dt.month, vn_dt.day, 0, 0, 0)


def days_remaining_in_month_vn(ref: datetime | None = None) -> int:
    """Number of remaining days in the current month including today (>= 1)."""
    vn_dt = to_vn(ref) or now_vn()
    total_days = calendar.monthrange(vn_dt.year, vn_dt.month)[1]
    return max(1, total_days - vn_dt.day + 1)
