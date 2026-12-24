# string: constants, capwords and Template. See docs/zenpy_string.md.

whitespace = " \t\n\r\x0b\x0c"
ascii_lowercase = "abcdefghijklmnopqrstuvwxyz"
ascii_uppercase = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ascii_letters = ascii_lowercase + ascii_uppercase
digits = "0123456789"
hexdigits = digits + "abcdef" + "ABCDEF"
octdigits = "01234567"
punctuation = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
printable = digits + ascii_letters + punctuation + whitespace

_first = "_" + ascii_letters
_rest = _first + digits
_none = ["<none>"]


def capwords(s, sep=None):
    words = [w.capitalize() for w in s.split(sep)]
    return (sep or " ").join(words)


def _name_end(text, i):
    # end of the identifier that starts at i, or i when there is none
    n = len(text)
    if i >= n or text[i] not in _first:
        return i
    i += 1
    while i < n and text[i] in _rest:
        i += 1
    return i


def _tokens(text):
    # [kind, start, end, name]: kind 0 = "$$", 1 = placeholder, 2 = invalid
    out = []
    n = len(text)
    i = text.find("$")
    while i >= 0:
        j = i + 1
        kind = 2
        name = None
        end = j
        if j < n and text[j] == "$":
            kind = 0
            end = j + 1
        elif j < n and text[j] == "{":
            k = _name_end(text, j + 1)
            if k > j + 1 and k < n and text[k] == "}":
                kind = 1
                name = text[j + 1:k]
                end = k + 1
        else:
            k = _name_end(text, j)
            if k > j:
                kind = 1
                name = text[j:k]
                end = k
        out.append([kind, i, end, name])
        next_at = text[end:].find("$")
        i = end + next_at if next_at >= 0 else -1
    return out


def _chars(s):
    return len(s) * 2 - len(s.ljust(len(s)))


class Template:
    def __init__(self, template):
        self.template = template

    def _invalid(self, at):
        lines = self.template[:at].splitlines(True)
        if not lines:
            lineno = 1
            colno = 1
        else:
            colno = _chars(self.template[:at]) - _chars("".join(lines[:-1]))
            lineno = len(lines)
        raise ValueError("Invalid placeholder in string: line %d, col %d" % (lineno, colno))

    def _fill(self, mapping, kws, safe):
        text = self.template
        out = []
        done = 0
        for t in _tokens(text):
            kind = t[0]
            start = t[1]
            end = t[2]
            name = t[3]
            out.append(text[done:start])
            done = end
            if kind == 0:
                out.append("$")
            elif kind == 1:
                if name in kws:
                    out.append(str(kws[name]))
                elif mapping is not _none and name in mapping:
                    out.append(str(mapping[name]))
                elif safe:
                    out.append(text[start:end])
                else:
                    raise KeyError(name)
            elif safe:
                out.append(text[start:end])
            else:
                self._invalid(start + 1)
        out.append(text[done:])
        return "".join(out)

    def substitute(self, mapping=_none, **kws):
        return self._fill(mapping, kws, False)

    def safe_substitute(self, mapping=_none, **kws):
        return self._fill(mapping, kws, True)

    def is_valid(self):
        for t in _tokens(self.template):
            if t[0] == 2:
                return False
        return True

    def get_identifiers(self):
        ids = []
        for t in _tokens(self.template):
            if t[0] == 1 and t[3] not in ids:
                ids.append(t[3])
        return ids
