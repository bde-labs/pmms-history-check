from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby
from typing import Dict, List, Optional, Tuple
from .pubcal import CalRow
from .rules import COLUMNS, classify_label, derived_window, in_range, parse_mdy, parse_value, range_text
from .textio import unquote


def evaluate(rows: List[Tuple[int, List[str]]], calendar: Optional[List[CalRow]], as_of: Optional[date], windows: bool) -> Tuple[List[str], int]:
    runs = ', '.join('{} x {}'.format(count, sum(1 for _ in group)) for count, group in groupby(len(fields) for _, fields in rows)) or 'none'
    lines = ['- - shape info: field-count-runs: ' + runs]
    has_error = False

    def emit(where: str, day: Optional[date], check: str, severity: str, message: str) -> None:
        nonlocal has_error
        lines.append('{} {} {} {}: {}'.format(where, day.isoformat() if day else '-', check, severity, message))
        if severity == 'error':
            has_error = True

    calendar_by_date = {row.publication: row for row in calendar} if calendar else {}
    previous = None  # type: Optional[Tuple[int, date]]
    dates = set()  # type: set
    methodology = False
    weekdays = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
    for number, fields in rows:
        where = str(number)
        raw_date = unquote(fields[0]) if fields else None
        day = parse_mdy(raw_date) if raw_date is not None else None
        if len(fields) not in (4, 8, 9):
            emit(where, day, 'shape', 'error', 'bad-field-count: {} fields; expected 4, 8 or 9'.format(len(fields)))
            continue
        if day is None:
            emit(where, None, 'shape', 'error', 'bad-date: date is not M/D/YYYY or not a real date')
            continue
        values = {}  # type: Dict[str, Decimal]
        for column, raw in zip(COLUMNS[1:], (fields + [''] * 9)[1:9]):
            cell = unquote(raw)
            if cell in ('', ' '):
                continue
            value = parse_value(cell) if cell is not None else None
            if value is None:
                emit(where, day, 'shape', 'error', 'bad-number: {} is not a decimal number'.format(column))
            elif not in_range(column, value):
                emit(where, day, 'shape', 'error', 'rate-range: {}={} is outside {}'.format(column, cell, range_text(column)))
            else:
                values[column] = value
        if previous:
            prev_line, prev_day = previous
            if day == prev_day:
                emit(where, day, 'date-label', 'error', 'duplicate-date: same date as line {}'.format(prev_line))
            elif day < prev_day:
                emit(where, day, 'date-label', 'error', 'date-order: earlier than line {} ({})'.format(prev_line, prev_day.isoformat()))
        previous = (number, day)
        dates.add(day)
        label = classify_label(day)
        if label == 'irregular-early-date':
            emit(where, day, 'date-label', 'info', 'irregular-early-date: {} label before 2004-01-08 (Friday expected)'.format(weekdays[day.weekday()]))
        elif label == 'wednesday-unexplained':
            emit(where, day, 'date-label', 'warn', 'wednesday-unexplained: Wednesday label and the next day is not a listed Thursday holiday')
        elif label == 'unexpected-weekday':
            emit(where, day, 'date-label', 'error', 'unexpected-weekday: {} label from 2004-01-08 (Thursday expected, or Wednesday before a listed Thursday holiday)'.format(weekdays[day.weekday()]))
        elif label == 'holiday-thursday':
            emit(where, day, 'date-label', 'warn', 'holiday-thursday: Thursday label on a listed holiday (Wednesday publication expected)')
        if 'pmms15' in values and day < date(1991, 8, 30):
            emit(where, day, 'columns-by-era', 'error', 'column-before-start: pmms15 has a value before 1991-08-30')
        if 'pmms51spread' in values and day < date(2016, 1, 7):
            emit(where, day, 'columns-by-era', 'warn', 'early-spread-value: pmms51spread has a value before 2016-01-07')
        if day > date(2022, 11, 10):
            for column in ('pmms30p', 'pmms15p', 'pmms51', 'pmms51p', 'pmms51m', 'pmms51spread'):
                if column in values:
                    emit(where, day, 'columns-by-era', 'error', 'retired-column-value: {} has a value after 2022-11-10'.format(column))
        if not methodology and day >= date(2022, 11, 17):
            emit(where, day, 'columns-by-era', 'info', 'methodology-break: survey now from Loan Product Advisor applications; do not splice without a flag')
            methodology = True
        if calendar and calendar[0].publication <= day <= calendar[-1].publication and day not in calendar_by_date:
            emit(where, day, 'calendar', 'error', 'not-in-calendar: date is not a publication date in the calendar')
        if windows:
            if day in calendar_by_date:
                row = calendar_by_date[day]
                window, source = (row.begin, row.end), 'calendar'
            else:
                window, source = derived_window(day), 'date rule'
            message = 'survey-window: {}..{} ({})'.format(window[0], window[1], source) if window else 'survey-window: unknown (no calendar row and no date rule for this label)'
            emit(where, day, 'window', 'info', message)
    if calendar:
        limit = (as_of if as_of is not None else max(dates)) if dates else None
        for index, row in enumerate(calendar):
            where, day = 'cal:{}'.format(row.line), row.publication
            if row.begin > row.end:
                emit(where, day, 'calendar', 'error', 'bad-window: window begins after it ends')
            if (day - row.end).days != 1:
                emit(where, day, 'calendar', 'error', 'bad-window: window does not end the day before publication')
            if row.begin.weekday() != 3:
                emit(where, day, 'calendar', 'error', 'bad-window: window does not begin on a Thursday')
            if index:
                end = calendar[index - 1].end
                gap = (row.begin - end).days
                if gap not in (1, 2):
                    emit(where, day, 'calendar', 'warn', 'window-gap: window begins {} days after the previous window ends ({}); 1 or 2 expected'.format(gap, end.isoformat()))
            if index + 1 < len(calendar) and (calendar[index + 1].begin - row.end).days == 2:
                emit(where, row.end + timedelta(days=1), 'calendar', 'info', 'uncovered-day: no survey window covers this day')
            if limit is not None and day <= limit and day not in dates:
                emit(where, day, 'calendar', 'error', 'missing-week: calendar publication date has no data row')
    return lines, int(has_error)
