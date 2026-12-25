# pprint: long lists and dicts, one item in each line. See docs/zenpy_small_modules.md.
import sys


def _key(item):
    return type(item[0]).__name__, item[0]


def _items(d, sort):
    pairs = list(d.items())
    if sort:
        try:
            pairs.sort()
        except TypeError:
            pairs.sort(key=_key)
    return pairs


def _line(x, sort):
    if type(x) == dict:
        return "{" + ", ".join([_line(k, sort) + ": " + _line(v, sort) for k, v in _items(x, sort)]) + "}"
    if type(x) == list:
        return "[" + ", ".join([_line(v, sort) for v in x]) + "]"
    if type(x) == tuple:
        return "(" + ", ".join([_line(v, sort) for v in x]) + (",)" if len(x) == 1 else ")")
    return repr(x)


# `room`: the columns after x in its last line
def _text(x, column, room, step, width, sort):
    line = _line(x, sort)
    if column + len(line) + room <= width or type(x) not in (dict, list, tuple, set) or not x:
        return line
    first, last = {"dict": "{}", "list": "[]", "tuple": "()", "set": "{}"}[type(x).__name__]
    column += step
    parts = []
    if type(x) == dict:
        items = _items(x, sort)
        for i, pair in enumerate(items):
            key = _line(pair[0], sort) + ": "
            after = room + 1 if i == len(items) - 1 else 1
            parts.append(key + _text(pair[1], column + len(key), after, step, width, sort))
    else:
        items = sorted(x) if type(x) == set else list(x)
        for i, item in enumerate(items):
            parts.append(_text(item, column, room + 1 if i == len(items) - 1 else 1, step, width, sort))
        if type(x) == tuple and len(x) == 1:
            last = ",)"
    return first + " " * (step - 1) + (",\n" + " " * column).join(parts) + last


def pformat(object, indent=1, width=80, depth=None, compact=False, sort_dicts=True):
    return _text(object, 0, 0, indent, width, sort_dicts)


def pprint(object, stream=None, indent=1, width=80, depth=None, compact=False, sort_dicts=True):
    (stream or sys.stdout).write(pformat(object, indent, width, sort_dicts=sort_dicts) + "\n")


def pp(object, stream=None, indent=1, width=80, sort_dicts=False):
    pprint(object, stream, indent, width, sort_dicts=sort_dicts)
