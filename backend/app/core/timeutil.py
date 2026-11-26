from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta, timezone

# Kazakhstan uses a single time zone, UTC+5, since 1 March 2024. Daily quotas reset at local midnight.
KZ_TZ = timezone(timedelta(hours=5), name="Asia/Almaty")


def now_utc() -> datetime:
    return datetime.now(UTC)


def kz_today() -> date:
    return datetime.now(KZ_TZ).date()


def next_kz_midnight_utc() -> datetime:
    tomorrow = kz_today() + timedelta(days=1)
    return datetime.combine(tomorrow, time(0, 0), tzinfo=KZ_TZ).astimezone(UTC)
