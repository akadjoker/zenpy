# fnmatch: names against shell patterns. No regular expressions, so it does not need the module re.

try:
    import sys
    _windows = getattr(sys, "platform", "") == "win32"
except ImportError:  # a host without sys
    _windows = False

_ANY = "?"
_STAR = "*"
_parsed = {}
# What a byte in the middle of a character looks like: indexing a string gives its UTF-8 bytes.
_low, _high = ["À"[1], "¿"[1]] if len("À") == 2 else ["", ""]


def _normcase(s):
    return s.replace("/", "\\").lower() if _windows else s


# The characters of a string: `?` must take a whole one.
def _chars(s):
    if not _low or not s or max(s) < _low:
        return list(s)
    out = []
    for b in s:
        if out and _low <= b <= _high:
            out[-1] = out[-1] + b
        else:
            out.append(b)
    return out


# The inside of [...]: [negated, characters, ranges]. The rules for a `-` are those of CPython's translate().
def _parse_set(c):
    chunks = []
    i = 0
    k = 2 if c[0] == "!" else 1
    while True:
        while k < len(c) and c[k] != "-":
            k += 1
        if k >= len(c):
            break
        chunks.append(c[i:k])
        i = k + 1
        k += 3
    if i < len(c):
        chunks.append(c[i:])
    else:
        chunks[-1].append("-")
    for k in range(len(chunks) - 1, 0, -1):
        if chunks[k - 1][-1] > chunks[k][0]:  # an empty range
            chunks[k - 1] = chunks[k - 1][:-1] + chunks[k][1:]
            del chunks[k]
    negated = len(chunks[0]) > 0 and chunks[0][0] == "!"
    if negated:
        chunks[0] = chunks[0][1:]
    chars = []
    ranges = []
    for k in range(len(chunks)):
        chars.extend(chunks[k])
        if k > 0:
            ranges.append([chunks[k - 1][-1], chunks[k][0]])
    return [negated, chars, ranges]


# A pattern as a list of characters, _ANY, _STAR and sets; a character that is one of those two is a set of one.
def _parse(pat):
    c = _chars(pat)
    items = []
    i = 0
    n = len(c)
    while i < n:
        ch = c[i]
        i += 1
        if ch == "*":
            if not items or items[-1] != _STAR:
                items.append(_STAR)
        elif ch == "[":
            j = i
            if j < n and c[j] == "!":
                j += 1
            if j < n and c[j] == "]":
                j += 1
            while j < n and c[j] != "]":
                j += 1
            if j >= n:
                items.append("[")
            else:
                items.append(_parse_set(c[i:j]))
                i = j + 1
        else:
            items.append(ch)
    return items


def _in_set(ch, item):
    found = ch in item[1]
    if not found:
        for low, high in item[2]:
            if low <= ch <= high:
                found = True
                break
    return found != item[0]


def _match_items(c, items):
    i = 0
    p = 0
    star = -1  # the last `*` seen, and the character it is tried up to
    mark = 0
    n = len(c)
    m = len(items)
    while i < n:
        if p < m:
            item = items[p]
            if isinstance(item, list):
                if _in_set(c[i], item):
                    i += 1
                    p += 1
                    continue
            elif item == _STAR:
                star = p
                mark = i
                p += 1
                continue
            elif item == _ANY or item == c[i]:
                i += 1
                p += 1
                continue
        if star < 0:
            return False
        mark += 1
        i = mark
        p = star + 1
    while p < m and items[p] == _STAR:
        p += 1
    return p == m


# Only `*`: the parts between the stars, each one found after the one before.
def _match_parts(name, parts):
    if len(parts) == 1:
        return name == parts[0]
    first = parts[0]
    last = parts[-1]
    if len(name) < len(first) + len(last) or not name.startswith(first) or not name.endswith(last):
        return False
    at = len(first)
    end = len(name) - len(last)
    for k in range(1, len(parts) - 1):
        found = name.find(parts[k], at)
        if found < 0 or found + len(parts[k]) > end:
            return False
        at = found + len(parts[k])
    return True


def _compile(pat):
    known = _parsed.get(pat)
    if known is None:
        if len(_parsed) >= 256:
            _parsed.clear()
        if "?" in pat or "[" in pat:
            known = [False, _parse(pat)]
        else:
            known = [True, pat.split("*")]
        _parsed[pat] = known
    return known


def fnmatchcase(name, pat):
    simple, items = _compile(pat)
    if simple:
        return _match_parts(name, items)
    return _match_items(_chars(name), items)


def fnmatch(name, pat):
    return fnmatchcase(_normcase(name), _normcase(pat))


def filter(names, pat):
    pat = _normcase(pat)
    return [name for name in names if fnmatchcase(_normcase(name), pat)]
