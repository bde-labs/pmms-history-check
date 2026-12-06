from typing import List, Tuple
from .errors import InputError
from .rules import COLUMNS
from .textio import split_lines


def parse_history_text(text: str) -> List[Tuple[int, List[str]]]:
    lines = split_lines(text)
    if not lines or lines[0] != ','.join(COLUMNS):
        raise InputError('invalid history header')
    return [(number, line.split(',')) for number, line in enumerate(lines[1:], 2)]
