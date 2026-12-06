from datetime import date
from typing import List, NamedTuple
from .errors import InputError
from .rules import parse_mdy
from .textio import split_lines


class CalRow(NamedTuple):
    line: int
    publication: date
    begin: date
    end: date


def parse_calendar_text(text: str) -> List[CalRow]:
    lines = split_lines(text)
    if not lines or lines[0] != 'publication,begin,end' or len(lines) < 2:
        raise InputError('invalid calendar header or empty calendar')
    rows = []  # type: List[CalRow]
    for number, line in enumerate(lines[1:], 2):
        fields = line.split(',')
        if len(fields) != 3:
            raise InputError('invalid calendar row at line {}'.format(number))
        values = [parse_mdy(field) for field in fields]
        if any(value is None for value in values):
            raise InputError('invalid calendar date at line {}'.format(number))
        publication, begin, end = values
        if rows and publication <= rows[-1].publication:
            raise InputError('calendar publications must increase')
        rows.append(CalRow(number, publication, begin, end))
    return rows
