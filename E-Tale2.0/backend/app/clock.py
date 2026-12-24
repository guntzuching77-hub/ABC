"""Tanggal kalender memakai WIB, supaya "hari aktif" dan jatuh tempo sama dengan kalender pengguna."""
from datetime import date, datetime, timedelta, timezone

WIB = timezone(timedelta(hours=7))


def today() -> date:
    return datetime.now(WIB).date()


def day(moment: datetime) -> date:
    return moment.astimezone(WIB).date()


def month_start(value: date) -> date:
    return value.replace(day=1)


def add_months(value: date, months: int) -> date:
    """Untuk tanggal 1: tanggal 1 pada n bulan kemudian."""
    index = value.year * 12 + value.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def month_end(value: date) -> date:
    return add_months(month_start(value), 1) - timedelta(days=1)
