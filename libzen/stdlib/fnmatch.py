# fnmatch: names against shell patterns. No regular expressions: only translate() needs the module re.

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


# The inside of [...] cut at each `-` that makes a range, by the rules of CPython's translate().
def _chunks(c):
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
    return chunks


# The inside of [...]: [negated, characters, ranges]
def _parse_set(c):
    chunks = _chunks(c)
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


def _escaped(s):
    return s.replace("\\", r"\\").replace("-", r"\-")


# The regular expression of a pattern, with the text CPython gives it.
def translate(pat):
    import re
    parts = [""]                    # the text between the stars
    stars = False
    c = _chars(pat)
    i = 0
    n = len(c)
    while i < n:
        ch = c[i]
        i += 1
        if ch == "*":
            if i < 2 or c[i - 2] != "*" or not stars:
                parts.append("")
            stars = True
            continue
        stars = False
        if ch == "?":
            piece = "."
        elif ch != "[":
            piece = re.escape(ch)
        else:
            j = i
            if j < n and c[j] == "!":
                j += 1
            if j < n and c[j] == "]":
                j += 1
            while j < n and c[j] != "]":
                j += 1
            if j >= n:
                piece = r"\["
            else:
                piece = _translate_set(c[i:j])
                i = j + 1
        parts[-1] = parts[-1] + piece
    text = parts[0]
    if len(parts) > 1:              # a part between two stars is matched once: (?>...) does not come back to it
        text += "".join(["(?>.*?" + part + ")" for part in parts[1:-1]]) + ".*" + parts[-1]
    return "(?s:" + text + r")\Z"


def _translate_set(c):
    if "-" in c:
        text = "-".join([_escaped("".join(chunk)) for chunk in _chunks(c)])
    else:
        text = "".join(c).replace("\\", r"\\")
    for sign in "&~|":
        text = text.replace(sign, "\\" + sign)
    if not text:
        return "(?!)"
    if text == "!":
        return "."
    if text[0] == "!":
        text = "^" + text[1:]
    elif text[0] in "^[":
        text = "\\" + text
    return "[" + text + "]"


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
