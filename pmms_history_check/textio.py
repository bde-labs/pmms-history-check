from typing import List, Optional
from .errors import InputError


def decode_utf8(data: bytes, name: str) -> str:
    if data.startswith(b'\xef\xbb\xbf'):
        data = data[3:]
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise InputError('invalid UTF-8') from exc


def split_lines(text: str) -> List[str]:
    lines = text.replace('\r\n', '\n').split('\n')
    if lines[-1] == '':
        lines.pop()
    return lines


def unquote(field: str) -> Optional[str]:
    if '"' not in field:
        return field
    if len(field) >= 2 and field[0] == '"' and field[-1] == '"' and '"' not in field[1:-1]:
        return field[1:-1]
    return None
