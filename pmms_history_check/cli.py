import argparse
import sys
from typing import List
from .errors import InputError
from .evaluate import evaluate
from .history import parse_history_text
from .pubcal import parse_calendar_text
from .rules import parse_iso
from .textio import decode_utf8


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description='Check a saved PMMS history CSV.')
    parser.add_argument('file')
    parser.add_argument('--calendar')
    parser.add_argument('--as-of')
    parser.add_argument('--windows', action='store_true')
    args = parser.parse_args(argv)
    if args.as_of is not None and not args.calendar:
        parser.error('--as-of needs --calendar')
    as_of = parse_iso(args.as_of) if args.as_of is not None else None
    if args.as_of is not None and as_of is None:
        parser.error('--as-of must be a real YYYY-MM-DD date')
    path = args.file
    try:
        with open(path, 'rb') as stream:
            rows = parse_history_text(decode_utf8(stream.read(), path))
        calendar = None
        if args.calendar:
            path = args.calendar
            with open(path, 'rb') as stream:
                calendar = parse_calendar_text(decode_utf8(stream.read(), path))
    except (InputError, OSError) as exc:
        print('input error: {}: {}'.format(path, exc), file=sys.stderr)
        return 2
    lines, code = evaluate(rows, calendar, as_of, args.windows)
    for line in lines:
        print(line)
    return code


def main_cli() -> int:
    return main(sys.argv[1:])
