import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional, Tuple

COLUMNS = ('date', 'pmms30', 'pmms30p', 'pmms15', 'pmms15p', 'pmms51', 'pmms51p', 'pmms51m', 'pmms51spread')


def parse_mdy(text: str) -> Optional[date]:
    match = re.fullmatch(r'(0?[1-9]|1[0-2])/(0?[1-9]|[12][0-9]|3[01])/([0-9]{4})', text)
    if match:
        try:
            return date(int(match[3]), int(match[1]), int(match[2]))
        except ValueError:
            pass
    return None


def parse_iso(text: str) -> Optional[date]:
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    return None


def parse_value(text: str) -> Optional[Decimal]:
    if re.fullmatch(r'-?(0|[1-9][0-9]?)(\.[0-9]{1,3})?', text):
        return Decimal(text)
    return None


def range_text(column: str) -> str:
    if column == 'pmms51spread':
        return '-25 <= value <= 25'
    if column in ('pmms30p', 'pmms15p', 'pmms51p'):
        return '0 <= value <= 25'
    return '0 < value <= 25'


def in_range(column: str, value: Decimal) -> bool:
    if column == 'pmms51spread':
        return Decimal(-25) <= value <= Decimal(25)
    if column in ('pmms30p', 'pmms15p', 'pmms51p'):
        return Decimal(0) <= value <= Decimal(25)
    return Decimal(0) < value <= Decimal(25)


def thanksgiving(year: int) -> date:
    first = date(year, 11, 1)
    return first + timedelta(days=(3 - first.weekday()) % 7 + 21)


def is_listed_holiday(day: date) -> bool:
    return ((day.month, day.day) in ((1, 1), (7, 4), (12, 25))
            or day == thanksgiving(day.year)
            or (day.year >= 2021 and (day.month, day.day) == (11, 11))
            or (day.year >= 2025 and (day.month, day.day) == (6, 19)))


def classify_label(day: date) -> str:
    if day < date(2004, 1, 8):
        return 'friday' if day.weekday() == 4 else 'irregular-early-date'
    if day.weekday() == 3:
        return 'holiday-thursday' if is_listed_holiday(day) else 'thursday'
    if day.weekday() == 2:
        return 'holiday-wed' if is_listed_holiday(day + timedelta(days=1)) else 'wednesday-unexplained'
    return 'unexpected-weekday'


def derived_window(day: date) -> Optional[Tuple[date, date]]:
    label = classify_label(day)
    if label in ('thursday', 'holiday-thursday'):
        return day - timedelta(days=7), day - timedelta(days=1)
    if label in ('holiday-wed', 'wednesday-unexplained'):
        return day - timedelta(days=6), day - timedelta(days=1)
    return None
