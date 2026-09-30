"""Relógio central. Os testes substituem `_override` para "viajar no tempo"."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

_override: datetime | None = None  # sempre com fuso


def now() -> datetime:
    return _override if _override is not None else datetime.now(timezone.utc)


def utcnow_naive() -> datetime:
    return now().astimezone(timezone.utc).replace(tzinfo=None)


def today_in(tz: str) -> date:
    return now().astimezone(ZoneInfo(tz)).date()


def set_now(value: datetime | None) -> None:
    global _override
    _override = value
