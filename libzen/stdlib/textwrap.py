# textwrap: wrap, fill, shorten, dedent, indent. See docs/zenpy_textwrap.md.
# Widths count characters; zen strings are UTF-8 bytes.

_spaces = "\t\n\x0b\x0c\r "
_lower = "abcdefghijklmnopqrstuvwxyz"
_digits = "0123456789"
_letters = _lower + "ABCDEFGHIJKLMNOPQRSTUVWXYZ_"
# characters past ASCII that are not part of a word
_marks = "—–‘’“”…«»„‚‹›°·¿¡§¶•€£¥¢©®™±×÷†‡′″→←↑↓≤≥≠≈"
_punct = "!\"'&.,?"


def _width(s):
    # number of characters: ljust pads by characters, len counts bytes
    return len(s) * 2 - len(s.ljust(len(s)))


def _chars(s):
    if _width(s) == len(s):
        return list(s)
    out = []
    for b in s:
        if out and len(b.ljust(1)) == 2:    # a continuation byte
            out[-1] = out[-1] + b
        else:
            out.append(b)
    return out


def _letter(c):
    if c in _letters:
        return True
    return c > "\x7f" and c not in _marks


def _word(c):
    return c in _digits or _letter(c)


def _split_hyphens(word, out):
    c = _chars(word)
    n = len(c)
    i = 0
    while i < n:
        # a dash of two or more between words is a chunk of its own
        if i > 0 and c[i] == "-" and (_word(c[i - 1]) or c[i - 1] in _punct):
            j = i
            while j < n and c[j] == "-":
                j += 1
            if j - i >= 2 and j < n and _word(c[j]):
                out.append("".join(c[i:j]))
                i = j
                continue
        j = i + 1
        while True:
            # break after "ab-" or "a-b-" when letters follow
            if j < n and c[j] == "-":
                before = j >= 2 and _letter(c[j - 2]) and _letter(c[j - 1])
                if not before:
                    before = j >= 3 and _letter(c[j - 3]) and c[j - 2] == "-" and _letter(c[j - 1])
                if before and j + 2 < n and _letter(c[j + 1]):
                    after = _letter(c[j + 2])
                    if not after:
                        after = c[j + 2] == "-" and j + 3 < n and _letter(c[j + 3])
                    if after:
                        j += 1
                        break
            if j >= n:
                break
            if (_word(c[j - 1]) or c[j - 1] in _punct) and c[j] == "-":
                k = j
                while k < n and c[k] == "-":
                    k += 1
                if k - j >= 2 and k < n and _word(c[k]):
                    break
            j += 1
        out.append("".join(c[i:j]))
        i = j


def _chunks(text, hyphens):
    out = []
    n = len(text)
    i = 0
    while i < n:
        j = i + 1
        if text[i] in _spaces:
            while j < n and text[j] in _spaces:
                j += 1
            out.append(text[i:j])
        else:
            while j < n and text[j] not in _spaces:
                j += 1
            word = text[i:j]
            if hyphens and "-" in word:
                _split_hyphens(word, out)
            else:
                out.append(word)
        i = j
    return out


def _expand_tabs(text, size):
    out = []
    column = 0
    for c in _chars(text):
        if c == "\t":
            if size > 0:
                pad = size - column % size
                out.append(" " * pad)
                column += pad
        else:
            out.append(c)
            column = 0 if c == "\n" or c == "\r" else column + 1
    return "".join(out)


class TextWrapper:
    def __init__(self, width=70, initial_indent="", subsequent_indent="", expand_tabs=True,
                 replace_whitespace=True, fix_sentence_endings=False, break_long_words=True,
                 drop_whitespace=True, break_on_hyphens=True, tabsize=8, max_lines=None,
                 placeholder=" [...]"):
        if fix_sentence_endings:
            raise NotImplementedError("textwrap: fix_sentence_endings is not implemented")
        self.width = width
        self.initial_indent = initial_indent
        self.subsequent_indent = subsequent_indent
        self.expand_tabs = expand_tabs
        self.replace_whitespace = replace_whitespace
        self.fix_sentence_endings = fix_sentence_endings
        self.break_long_words = break_long_words
        self.drop_whitespace = drop_whitespace
        self.break_on_hyphens = break_on_hyphens
        self.tabsize = tabsize
        self.max_lines = max_lines
        self.placeholder = placeholder

    def _long_word(self, chunks, line, used, width):
        space = 1 if width < 1 else width - used
        if self.break_long_words:
            c = _chars(chunks[-1])
            end = space
            if self.break_on_hyphens and len(c) > space:
                hyphen = space - 1
                while hyphen >= 0 and c[hyphen] != "-":
                    hyphen -= 1
                if hyphen > 0:
                    for k in range(hyphen):
                        if c[k] != "-":
                            end = hyphen + 1
                            break
            line.append("".join(c[:end]))
            chunks[-1] = "".join(c[end:])
        elif not line:
            line.append(chunks.pop())

    def _fit(self, chunks):
        if self.width <= 0:
            raise ValueError("invalid width %r (must be > 0)" % self.width)
        max_lines = self.max_lines
        placeholder = self.placeholder
        drop = self.drop_whitespace
        if max_lines is not None:
            indent = self.subsequent_indent if max_lines > 1 else self.initial_indent
            if _width(indent) + _width(placeholder.lstrip()) > self.width:
                raise ValueError("placeholder too large for max width")
        lines = []
        chunks.reverse()
        while chunks:
            line = []
            used = 0
            indent = self.subsequent_indent if lines else self.initial_indent
            width = self.width - _width(indent)
            if drop and chunks[-1].strip() == "" and lines:
                chunks.pop()
            while chunks:
                size = _width(chunks[-1])
                if used + size > width:
                    break
                line.append(chunks.pop())
                used += size
            if chunks and _width(chunks[-1]) > width:
                self._long_word(chunks, line, used, width)
                used = 0
                for piece in line:
                    used += _width(piece)
            if drop and line and line[-1].strip() == "":
                used -= _width(line[-1])
                line.pop()
            if not line:
                continue
            if (max_lines is None or len(lines) + 1 < max_lines
                    or (not chunks or drop and len(chunks) == 1 and not chunks[0].strip())
                    and used <= width):
                lines.append(indent + "".join(line))
                continue
            # the last line allowed, with text left over: end it with the placeholder
            placed = False
            while line:
                if line[-1].strip() and used + _width(placeholder) <= width:
                    line.append(placeholder)
                    lines.append(indent + "".join(line))
                    placed = True
                    break
                used -= _width(line[-1])
                line.pop()
            if not placed:
                if lines:
                    previous = lines[-1].rstrip()
                    if _width(previous) + _width(placeholder) <= self.width:
                        lines[-1] = previous + placeholder
                        break
                lines.append(indent + placeholder.lstrip())
            break
        return lines

    def wrap(self, text):
        if self.expand_tabs:
            text = _expand_tabs(text, self.tabsize)
        if self.replace_whitespace:
            for c in "\t\n\x0b\x0c\r":
                if c in text:
                    text = text.replace(c, " ")
        return self._fit(_chunks(text, self.break_on_hyphens))

    def fill(self, text):
        return "\n".join(self.wrap(text))


def wrap(text, width=70, **kw):
    return TextWrapper(width, **kw).wrap(text)


def fill(text, width=70, **kw):
    return TextWrapper(width, **kw).fill(text)


def shorten(text, width, **kw):
    w = TextWrapper(width, max_lines=1, **kw)
    return w.fill(" ".join(text.strip().split()))


def dedent(text):
    lines = text.split("\n")
    margin = None
    for i in range(len(lines)):
        line = lines[i]
        rest = line.lstrip(" \t")
        if rest == "":
            lines[i] = ""           # only spaces and tabs: the line becomes empty
            continue
        lead = line[:len(line) - len(rest)]
        if margin is None:
            margin = lead
        elif not lead.startswith(margin):
            n = 0
            while n < len(lead) and n < len(margin) and lead[n] == margin[n]:
                n += 1
            margin = margin[:n]
    if margin:
        size = len(margin)
        lines = [s[size:] if s.startswith(margin) else s for s in lines]
    return "\n".join(lines)


def indent(text, prefix, predicate=None):
    out = []
    for line in text.splitlines(True):
        if line.strip() if predicate is None else predicate(line):
            out.append(prefix)
        out.append(line)
    return "".join(out)
