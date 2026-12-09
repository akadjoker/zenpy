# textkit.py - text-processing toolkit written from scratch (no re), diffed line by line against CPython.
#
#   1. regex engine: parser, backtracking matcher, Thompson NFA run as a Pike VM, search/findall/sub/split,
#      cross-check of both matchers on patterns and strings made by an LCG
#   2. Markdown to HTML: headings, paragraphs, emphasis, code, fenced code, nested lists, links, quotes, tables
#   3. layout: greedy and minimum-raggedness line breaking, justification, Liang hyphenation, columns
#   4. diff: LCS and Myers, unified diff with hunks
#   5. word frequency report sorted by several keys
#
# Run: python3 textkit.py > a; zen textkit.py > b; diff a b
# TEXTKIT_TRIALS=n changes the number of random regex patterns (default 400).

import os

TRIALS = int(os.getenv("TEXTKIT_TRIALS") or "400")


# ---------------------------------------------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------------------------------------------

class LCG:
    def __init__(self, seed):
        self.state = seed & 0x7FFFFFFF

    def next_int(self):
        self.state = (self.state * 1103515245 + 12345) & 0x7FFFFFFF
        return self.state

    def below(self, n):
        return (self.next_int() >> 8) % n

    def pick(self, xs):
        return xs[self.below(len(xs))]

    def stream(self, n, limit):
        for _ in range(n):
            yield self.below(limit)


class Digest:
    """A running 31-bit hash of everything fed to it, printed at the end of each section."""

    def __init__(self):
        self.h = 7
        self.count = 0

    def feed(self, text):
        h = self.h
        for c in text:
            o = ord(c)
            if o >= 128:
                # a non-ASCII character counts as 255 once: zen walks its UTF-8 bytes, CPython its code point
                if (o & 0xC0) == 0x80:
                    continue
                o = 255
            h = (h * 131 + o) & 0x7FFFFFFF
        self.h = h
        self.count += 1

    def hexdigest(self):
        return "%08x/%d" % (self.h, self.count)


DIGEST = Digest()


def emit(line=""):
    DIGEST.feed(line)
    print(line)


def section(title):
    emit("")
    emit("=" * 78)
    emit(title)
    emit("=" * 78)


def ulen(s):
    """Number of code points, the same whether s is code points (CPython) or UTF-8 bytes (zen).
    A byte 10xxxxxx is a continuation byte; every letter used here is at or above U+00C0."""
    n = 0
    for c in s:
        if (ord(c) & 0xC0) != 0x80:
            n += 1
    return n


def uchars(s):
    """The characters of s as a list. list(s) in zen gives the UTF-8 bytes, so continuation bytes are glued back
    onto the byte before them; in CPython no character used here is in U+0080..U+00BF, so nothing is glued."""
    out = []
    for c in s:
        if out and (ord(c) & 0xC0) == 0x80:
            out[-1] = out[-1] + c
        else:
            out.append(c)
    return out


def is_ascii(s):
    for c in s:
        if ord(c) >= 128:
            return False
    return True


def upad(s, width):
    """ljust by code points (ljust itself counts bytes in zen)."""
    return s + " " * (width - ulen(s))


def qlist(xs):
    """Lists of strings printed the same way by both (repr of a list of str)."""
    return "[" + ", ".join(["'" + x + "'" for x in xs]) + "]"


# ---------------------------------------------------------------------------------------------------------------
# 1. regex engine
# ---------------------------------------------------------------------------------------------------------------

WORD_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
SPACE_CHARS = " \t\n\r\f\v"


def is_digit(c):
    return "0" <= c <= "9"


def is_word(c):
    return len(c) == 1 and c in WORD_CHARS


def is_space(c):
    return len(c) == 1 and c in SPACE_CHARS


class RegexError(ValueError):
    pass


class RNode:
    kind = "node"

    def nullable(self):
        return False

    def show(self):
        return "?"

    def count_nodes(self):
        return 1


class RChar(RNode):
    kind = "char"

    def __init__(self, ch):
        self.ch = ch

    def show(self):
        if self.ch in ".^$|()[]{}*+?\\":
            return "\\" + self.ch
        return self.ch


class RAny(RNode):
    kind = "any"

    def show(self):
        return "."


class RClass(RNode):
    kind = "class"

    def __init__(self, items, negated):
        self.items = items          # [kind, lo, hi]: kind "r" a range, "d" "w" "s" a shorthand
        self.negated = negated

    def test(self, c):
        hit = False
        for it in self.items:
            k = it[0]
            if k == "r":
                if it[1] <= c <= it[2]:
                    hit = True
            elif k == "d":
                hit = hit or is_digit(c)
            elif k == "w":
                hit = hit or is_word(c)
            elif k == "s":
                hit = hit or is_space(c)
            if hit:
                break
        return hit != self.negated

    def show(self):
        parts = []
        for it in self.items:
            if it[0] == "r":
                lo = it[1]
                hi = it[2]
                if lo in "]\\^-":
                    lo = "\\" + lo
                if hi in "]\\^-":
                    hi = "\\" + hi
                parts.append(lo if it[1] == it[2] else lo + "-" + hi)
            else:
                parts.append("\\" + it[0])
        return "[" + ("^" if self.negated else "") + "".join(parts) + "]"


def shorthand_class(letter):
    lower = letter.lower()
    return RClass([[lower, "", ""]], letter != lower)


class RAnchor(RNode):
    kind = "anchor"

    def __init__(self, at_start):
        self.at_start = at_start

    def nullable(self):
        return True

    def show(self):
        return "^" if self.at_start else "$"


class RGroup(RNode):
    kind = "group"

    def __init__(self, index, child):
        self.index = index          # -1: (?:...)
        self.child = child

    def nullable(self):
        return self.child.nullable()

    def show(self):
        head = "(?:" if self.index < 0 else "("
        return head + self.child.show() + ")"

    def count_nodes(self):
        return 1 + self.child.count_nodes()


class RCat(RNode):
    kind = "cat"

    def __init__(self, parts):
        self.parts = parts

    def nullable(self):
        return all([p.nullable() for p in self.parts])

    def show(self):
        # a list and join, not out += p.show(): see gen_pattern (debug alias scan, scratchpad alias5.py)
        out = []
        for p in self.parts:
            out.append(p.show() if p.kind != "alt" else "(?:" + p.show() + ")")
        return "".join(out)

    def count_nodes(self):
        return 1 + sum([p.count_nodes() for p in self.parts])


class RAlt(RNode):
    kind = "alt"

    def __init__(self, options):
        self.options = options

    def nullable(self):
        return any([o.nullable() for o in self.options])

    def show(self):
        return "|".join([o.show() for o in self.options])

    def count_nodes(self):
        return 1 + sum([o.count_nodes() for o in self.options])


class REmpty(RNode):
    kind = "empty"

    def nullable(self):
        return True

    def show(self):
        return ""


class RRepeat(RNode):
    kind = "repeat"

    def __init__(self, child, lo, hi, greedy):
        self.child = child
        self.lo = lo
        self.hi = hi                # -1: no upper bound
        self.greedy = greedy

    def nullable(self):
        return self.lo == 0 or self.child.nullable()

    def quant(self):
        if self.lo == 0 and self.hi == -1:
            q = "*"
        elif self.lo == 1 and self.hi == -1:
            q = "+"
        elif self.lo == 0 and self.hi == 1:
            q = "?"
        elif self.hi == -1:
            q = "{%d,}" % self.lo
        elif self.lo == self.hi:
            q = "{%d}" % self.lo
        else:
            q = "{%d,%d}" % (self.lo, self.hi)
        return q if self.greedy else q + "?"

    def show(self):
        inner = self.child.show()
        if self.child.kind in ("cat", "alt", "repeat", "empty"):
            inner = "(?:" + inner + ")"
        return inner + self.quant()

    def count_nodes(self):
        return 1 + self.child.count_nodes()


class RegexParser:
    def __init__(self, pattern):
        self.p = pattern
        self.i = 0
        self.ngroups = 0

    def peek(self):
        return self.p[self.i] if self.i < len(self.p) else ""

    def fail(self, what):
        raise RegexError("%s at position %d" % (what, self.i))

    def parse(self):
        node = self.parse_alt()
        if self.i < len(self.p):
            self.fail("unbalanced parenthesis")
        return node

    def parse_alt(self):
        options = [self.parse_cat()]
        while self.peek() == "|":
            self.i += 1
            options.append(self.parse_cat())
        return options[0] if len(options) == 1 else RAlt(options)

    def parse_cat(self):
        parts = []
        while self.i < len(self.p) and self.p[self.i] not in "|)":
            parts.append(self.parse_repeat())
        if not parts:
            return REmpty()
        return parts[0] if len(parts) == 1 else RCat(parts)

    def read_int(self):
        start = self.i
        while self.i < len(self.p) and is_digit(self.p[self.i]):
            self.i += 1
        if start == self.i:
            return -1
        return int(self.p[start:self.i])

    def parse_braces(self):
        """At '{': returns [lo, hi] and moves past '}', or None (and stays) when it is a literal '{'."""
        save = self.i
        self.i += 1
        lo = self.read_int()
        hi = lo
        if self.peek() == ",":
            self.i += 1
            hi = self.read_int()
        if lo < 0 or self.peek() != "}":
            self.i = save
            return None
        self.i += 1
        if hi >= 0 and hi < lo:
            self.fail("min repeat greater than max repeat")
        return [lo, hi]

    def parse_repeat(self):
        if self.peek() in ("*", "+", "?"):
            self.fail("nothing to repeat")
        atom = self.parse_atom()
        c = self.peek()
        bounds = None
        if c == "*":
            bounds = [0, -1]
        elif c == "+":
            bounds = [1, -1]
        elif c == "?":
            bounds = [0, 1]
        if bounds is not None:
            self.i += 1
        elif c == "{":
            bounds = self.parse_braces()
        if bounds is None:
            return atom
        if atom.kind == "anchor":
            self.fail("nothing to repeat")
        greedy = True
        if self.peek() == "?":
            greedy = False
            self.i += 1
        if self.peek() in ("*", "+") and self.peek() != "":
            self.fail("multiple repeat")
        return RRepeat(atom, bounds[0], bounds[1], greedy)

    def parse_atom(self):
        c = self.p[self.i]
        self.i += 1
        if c == "(":
            index = -1
            if self.p[self.i:self.i + 2] == "?:":
                self.i += 2
            else:
                self.ngroups += 1
                index = self.ngroups
            child = self.parse_alt()
            if self.peek() != ")":
                self.fail("missing ), unterminated subpattern")
            self.i += 1
            return RGroup(index, child)
        if c == "[":
            return self.parse_class()
        if c == ".":
            return RAny()
        if c == "^":
            return RAnchor(True)
        if c == "$":
            return RAnchor(False)
        if c == "\\":
            if self.i >= len(self.p):
                self.fail("bad escape (end of pattern)")
            e = self.p[self.i]
            self.i += 1
            if e in "dwsDWS":
                return shorthand_class(e)
            if e == "n":
                return RChar("\n")
            if e == "t":
                return RChar("\t")
            return RChar(e)
        if c == ")":
            self.fail("unbalanced parenthesis")
        return RChar(c)

    def class_char(self):
        c = self.p[self.i]
        self.i += 1
        if c == "\\":
            e = self.p[self.i]
            self.i += 1
            if e in "dws":
                return ["", e]
            return [e, ""]
        return [c, ""]

    def parse_class(self):
        negated = False
        if self.peek() == "^":
            negated = True
            self.i += 1
        items = []
        first = True
        while True:
            if self.i >= len(self.p):
                self.fail("unterminated character set")
            if self.p[self.i] == "]" and not first:
                self.i += 1
                break
            first = False
            a = self.class_char()
            if a[1] != "":
                items.append([a[1], "", ""])
                continue
            if self.peek() == "-" and self.i + 1 < len(self.p) and self.p[self.i + 1] != "]":
                self.i += 1
                b = self.class_char()
                if b[1] != "" or b[0] < a[0]:
                    self.fail("bad character range")
                items.append(["r", a[0], b[0]])
            else:
                items.append(["r", a[0], a[0]])
        return RClass(items, negated)


class Match:
    def __init__(self, text, caps):
        self.text = text
        self.caps = caps

    def start(self, g=0):
        return self.caps[2 * g]

    def end(self, g=0):
        return self.caps[2 * g + 1]

    def group(self, g=0):
        a = self.caps[2 * g]
        if a < 0:
            return None
        return self.text[a:self.caps[2 * g + 1]]

    def groups(self):
        return [self.group(g) for g in range(1, len(self.caps) // 2)]

    def describe(self):
        gs = ["None" if x is None else "'" + x + "'" for x in self.groups()]
        out = "%d-%d '%s'" % (self.start(), self.end(), self.group())
        if gs:
            out += " groups=[" + ", ".join(gs) + "]"
        return out


class Matcher:
    """Base: a compiled pattern. Subclasses give match_at(text, pos) -> caps list or None."""
    name = "base"

    def __init__(self, pattern):
        parser = RegexParser(pattern)
        self.pattern = pattern
        self.ast = parser.parse()
        self.ngroups = parser.ngroups
        self.steps = 0

    def fresh_caps(self):
        return [-1] * (2 * (self.ngroups + 1))

    def match_at(self, text, pos):
        return None

    def search(self, text, pos=0):
        for start in range(pos, len(text) + 1):
            caps = self.match_at(text, start)
            if caps is not None:
                return Match(text, caps)
        return None

    def finditer(self, text):
        # a list, not a generator: the backtracker recurses a few frames per character, and a zen
        # generator stops near 60 levels of recursion (RecursionError: stack overflow (data))
        out = []
        pos = 0
        while pos <= len(text):
            m = self.search(text, pos)
            if m is None:
                break
            out.append(m)
            pos = m.end() + 1 if m.end() == m.start() else m.end()
        return out

    def findall(self, text):
        out = []
        for m in self.finditer(text):
            if self.ngroups == 0:
                out.append(m.group())
            elif self.ngroups == 1:
                out.append(m.group(1) or "")
            else:
                out.append("/".join([g or "" for g in m.groups()]))
        return out

    def expand(self, m, repl):
        out = []
        i = 0
        while i < len(repl):
            c = repl[i]
            if c == "\\" and i + 1 < len(repl) and is_digit(repl[i + 1]):
                out.append(m.group(int(repl[i + 1])) or "")
                i += 2
                continue
            out.append(c)
            i += 1
        return "".join(out)

    def sub(self, repl, text, count=0):
        out = []
        last = 0
        n = 0
        for m in self.finditer(text):
            if count and n >= count:
                break
            out.append(text[last:m.start()])
            if callable(repl):
                out.append(repl(m))
            else:
                out.append(self.expand(m, repl))
            last = m.end()
            n += 1
        out.append(text[last:])
        return "".join(out)

    def split(self, text, maxsplit=0):
        out = []
        last = 0
        n = 0
        for m in self.finditer(text):
            if maxsplit and n >= maxsplit:
                break
            if m.end() == m.start() and (m.start() == 0 or m.start() == len(text)):
                continue
            out.append(text[last:m.start()])
            out += [g or "" for g in m.groups()]
            last = m.end()
            n += 1
        out.append(text[last:])
        return out


class BacktrackMatcher(Matcher):
    name = "backtrack"

    def match_at(self, text, pos):
        caps = self.fresh_caps()
        end = self.walk(self.ast, text, pos, caps, lambda j: j)
        if end < 0:
            return None
        caps[0] = pos
        caps[1] = end
        return caps

    def walk(self, node, s, i, caps, k):
        self.steps += 1
        t = node.kind
        if t == "char":
            if i < len(s) and s[i] == node.ch:
                return k(i + 1)
            return -1
        if t == "any":
            if i < len(s) and s[i] != "\n":
                return k(i + 1)
            return -1
        if t == "class":
            if i < len(s) and node.test(s[i]):
                return k(i + 1)
            return -1
        if t == "anchor":
            ok = (i == 0) if node.at_start else (i == len(s))
            return k(i) if ok else -1
        if t == "empty":
            return k(i)
        if t == "cat":
            return self.walk_cat(node.parts, 0, s, i, caps, k)
        if t == "alt":
            for opt in node.options:
                r = self.walk(opt, s, i, caps, k)
                if r >= 0:
                    return r
            return -1
        if t == "group":
            if node.index < 0:
                return self.walk(node.child, s, i, caps, k)
            g = node.index

            def close(j):
                old_a = caps[2 * g]
                old_b = caps[2 * g + 1]
                caps[2 * g] = i
                caps[2 * g + 1] = j
                r = k(j)
                if r < 0:
                    caps[2 * g] = old_a
                    caps[2 * g + 1] = old_b
                return r
            return self.walk(node.child, s, i, caps, close)
        return self.walk_repeat(node, s, i, caps, k, 0)

    def walk_cat(self, parts, idx, s, i, caps, k):
        if idx == len(parts):
            return k(i)
        return self.walk(parts[idx], s, i, caps, lambda j: self.walk_cat(parts, idx + 1, s, j, caps, k))

    def walk_repeat(self, node, s, i, caps, k, count):
        def again(j):
            if j == i and count >= node.lo:
                return -1
            return self.walk_repeat(node, s, j, caps, k, count + 1)
        if count < node.lo:
            return self.walk(node.child, s, i, caps, again)
        can_more = node.hi < 0 or count < node.hi
        if node.greedy:
            if can_more:
                r = self.walk(node.child, s, i, caps, again)
                if r >= 0:
                    return r
            return k(i)
        r = k(i)
        if r >= 0 or not can_more:
            return r
        return self.walk(node.child, s, i, caps, again)


class PikeMatcher(Matcher):
    """Thompson construction to a program, run as a Pike VM (threads in priority order, leftmost-first)."""
    name = "pike"

    def __init__(self, pattern):
        super().__init__(pattern)
        self.prog = []
        self.gen(self.ast)
        self.prog.append(["match", None, 0])

    def put(self, op, a=None, b=0):
        self.prog.append([op, a, b])
        return len(self.prog) - 1

    def gen(self, node):
        t = node.kind
        if t == "char":
            self.put("char", node.ch)
        elif t == "any":
            self.put("any")
        elif t == "class":
            self.put("class", node)
        elif t == "anchor":
            self.put("bol" if node.at_start else "eol")
        elif t == "empty":
            pass
        elif t == "cat":
            for p in node.parts:
                self.gen(p)
        elif t == "alt":
            jumps = []
            for idx, opt in enumerate(node.options):
                if idx < len(node.options) - 1:
                    sp = self.put("split", len(self.prog) + 1, -1)
                    self.gen(opt)
                    jumps.append(self.put("jmp", -1))
                    self.prog[sp][2] = len(self.prog)
                else:
                    self.gen(opt)
            for j in jumps:
                self.prog[j][1] = len(self.prog)
        elif t == "group":
            if node.index < 0:
                self.gen(node.child)
            else:
                self.put("save", 2 * node.index)
                self.gen(node.child)
                self.put("save", 2 * node.index + 1)
        else:
            self.gen_repeat(node)

    def split_to(self, here_first, other):
        """A split whose preferred branch is the next instruction when here_first (greedy)."""
        pc = len(self.prog)
        if here_first:
            return self.put("split", pc + 1, other)
        return self.put("split", other, pc + 1)

    def gen_repeat(self, node):
        for _ in range(node.lo):
            self.gen(node.child)
        if node.hi < 0:
            top = self.split_to(node.greedy, -1)
            self.gen(node.child)
            self.put("jmp", top)
            exit_pc = len(self.prog)
            if node.greedy:
                self.prog[top][2] = exit_pc
            else:
                self.prog[top][1] = exit_pc
            return
        splits = []
        for _ in range(node.hi - node.lo):
            splits.append(self.split_to(node.greedy, -1))
            self.gen(node.child)
        exit_pc = len(self.prog)
        for sp in splits:
            if node.greedy:
                self.prog[sp][2] = exit_pc
            else:
                self.prog[sp][1] = exit_pc

    def add(self, lst, seen, pc, s, i, caps):
        if pc in seen:
            return
        seen.add(pc)
        self.steps += 1
        ins = self.prog[pc]
        op = ins[0]
        if op == "jmp":
            self.add(lst, seen, ins[1], s, i, caps)
        elif op == "split":
            self.add(lst, seen, ins[1], s, i, caps)
            self.add(lst, seen, ins[2], s, i, caps)
        elif op == "save":
            c2 = caps[:]
            c2[ins[1]] = i
            self.add(lst, seen, pc + 1, s, i, c2)
        elif op == "bol":
            if i == 0:
                self.add(lst, seen, pc + 1, s, i, caps)
        elif op == "eol":
            if i == len(s):
                self.add(lst, seen, pc + 1, s, i, caps)
        else:
            lst.append([pc, caps])

    def match_at(self, text, pos):
        clist = []
        self.add(clist, set(), 0, text, pos, self.fresh_caps())
        found = None
        i = pos
        while clist:
            nlist = []
            seen = set()
            c = text[i] if i < len(text) else ""
            for th in clist:
                ins = self.prog[th[0]]
                op = ins[0]
                if op == "match":
                    found = th[1][:]
                    found[0] = pos
                    found[1] = i
                    break
                ok = False
                if c != "":
                    if op == "char":
                        ok = c == ins[1]
                    elif op == "any":
                        ok = c != "\n"
                    elif op == "class":
                        ok = ins[1].test(c)
                if ok:
                    self.add(nlist, seen, th[0] + 1, text, i + 1, th[1])
            clist = nlist
            i += 1
        return found


def compile_both(pattern):
    return [BacktrackMatcher(pattern), PikeMatcher(pattern)]


def regex_fixed_cases():
    section("1a. regex: fixed patterns")
    cases = [
        [r"(\d+)-(\d+)", "pages 10-20, 33-4 and 7-"],
        [r"[A-Za-z_]\w*", "x1 = foo_bar(9, _tmp) + 2y"],
        [r"a{2,3}", "a aa aaa aaaa aaaaa"],
        [r"a{2,3}?", "a aa aaa aaaa aaaaa"],
        [r"(foo|bar)+baz", "foobarbaz barbaz fooba bazbaz"],
        [r"^\s*#", "   # comment"],
        [r"<.+>", "<a><b></b></a>"],
        [r"<.+?>", "<a><b></b></a>"],
        [r"(\w+)@(\w+)\.(com|org)", "mail ana@exemplo.org or rui@site.com now"],
        [r"\d{4}-\d{2}-\d{2}", "on 2026-12-08 and 1999-1-1 and 2000-02-29"],
        [r"[^aeiou\s]+", "programming languages"],
        [r"(a|ab)(c|bcd)(d*)", "abcd"],
        [r"x*", "axxbx"],
        [r"(a*)b", "aaab b ab"],
        [r"(?:ab)+", "ababab abx"],
        [r"colou?r", "color colour colouur"],
        [r"\bq", "no word boundary here"],
        [r"[\d.]+", "pi=3.14159 e=2.71 v1.2.3"],
        [r"(\w)(\w)?", "abc d"],
        [r"\$\d+(\.\d\d)?", "cost $12.50 or $7 or $3.1"],
    ]
    for case in cases:
        pat = case[0]
        text = case[1]
        try:
            bt = BacktrackMatcher(pat)
        except RegexError as e:
            emit("%-24s error: %s" % (pat, str(e)))
            continue
        pk = PikeMatcher(pat)
        m = bt.search(text)
        m2 = pk.search(text)
        same = (m is None and m2 is None) or (m is not None and m2 is not None and m.caps == m2.caps)
        emit("pattern %r on %r" % (pat, text))
        emit("  search : %s %s" % ("none" if m is None else m.describe(), "" if same else "PIKE DIFFERS"))
        fa = bt.findall(text)
        emit("  findall: " + qlist(fa) + ("" if fa == pk.findall(text) else " PIKE DIFFERS"))
        emit("  split  : " + qlist(bt.split(text)))
        emit("  prog   : %d instructions, ast %d nodes, %d groups" % (len(pk.prog), bt.ast.count_nodes(), bt.ngroups))


def regex_sub_cases():
    section("1b. regex: sub and split")
    date = PikeMatcher(r"(\d+)/(\d+)/(\d+)")
    emit(date.sub(r"\3-\2-\1", "born 8/12/1990, moved 1/2/2005."))
    words = BacktrackMatcher(r"\w+")
    emit(words.sub(lambda m: m.group().upper() if len(m.group()) > 3 else m.group(), "the quick brown fox is here"))
    emit(words.sub("<\\0>", "a bb ccc", 2))
    counter = [0]

    def numbered(m):
        counter[0] += 1
        return "%s#%d" % (m.group(), counter[0])
    emit(PikeMatcher(r"[aeiou]").sub(numbered, "education"))
    emit(qlist(PikeMatcher(r"\s*[,;]\s*").split("a , b;c ;  d,,e")))
    emit(qlist(PikeMatcher(r"(-)").split("2026-12-08")))
    emit(qlist(BacktrackMatcher(r"\s+").split("  lead and trail  ", 2)))
    emit(qlist(PikeMatcher(r"x*").split("axbxxc")))
    camel = PikeMatcher(r"([a-z0-9])([A-Z])")
    for name in ["parseHtmlDocument", "XMLHttpRequest", "getV2Value", "already_snake"]:
        emit("%-20s -> %s" % (name, camel.sub(r"\1_\2", name).lower()))
    emit("errors:")
    for bad in ["(ab", "ab)", "*a", "[abc", "a{3,1}", "a**", "x\\", "[z-a]", "^*"]:
        try:
            BacktrackMatcher(bad)
            emit("  %-8s compiled" % bad)
        except RegexError as e:
            emit("  %-8s %s: %s" % (bad, type(e).__name__, e))
        except ValueError as e:
            emit("  %-8s ValueError?: %s" % (bad, e))


ALPHA = "abc"


def gen_leaf(rng):
    r = rng.below(10)
    if r < 7:
        return RChar(rng.pick(ALPHA))
    if r < 8:
        return RAny()
    lo = rng.pick("abc")
    hi = rng.pick("bcd")
    if hi < lo:
        hi = lo
    items = [["r", lo, hi]]
    if rng.below(3) == 0:
        items.append(["r", "d", "d"])
    return RClass(items, rng.below(4) == 0)


def gen_ast(rng, depth):
    r = rng.below(12)
    if depth <= 0 or r < 3:
        return gen_leaf(rng)
    if r < 6:
        return RCat([gen_ast(rng, depth - 1) for _ in range(2 + rng.below(2))])
    if r < 7:
        return RAlt([gen_ast(rng, depth - 1), gen_ast(rng, depth - 1)])
    if r < 10:
        child = gen_ast(rng, depth - 1)
        if child.nullable() or child.kind == "repeat":
            child = gen_leaf(rng)
        q = rng.below(6)
        bounds = [[0, -1], [1, -1], [0, 1], [2, 2], [1, 3], [2, -1]][q]
        return RRepeat(child, bounds[0], bounds[1], rng.below(3) != 0)
    return RGroup(1, gen_ast(rng, depth - 1))


def gen_pattern(rng):
    ast = gen_ast(rng, 4)
    text = ast.show()
    if ast.kind == "alt":
        text = "(?:" + text + ")"
    r = rng.below(8)
    # not text = text + "$" (nor head + text + tail): an in-place string append right after ast.show() trips
    # the debug alias scan of the ASAN / GC-stress builds (scratchpad alias5.py)
    head = "^" if r == 0 else ""
    tail = "$" if r == 1 else ""
    return "".join([head, text, tail])


def gen_subject(rng):
    n = rng.below(11)
    return "".join([rng.pick("abcd") for _ in range(n)])


def regex_crosscheck():
    section("1c. regex: backtracking vs Pike VM on %d random patterns" % TRIALS)
    rng = LCG(20261208)
    agree = 0
    disagree = 0
    found = 0
    roundtrip_bad = 0
    bt_steps = 0
    pk_steps = 0
    lengths = {}
    for t in range(TRIALS):
        pat = gen_pattern(rng)
        both = compile_both(pat)
        bt = both[0]
        pk = both[1]
        again = RegexParser(bt.ast.show()).parse().show()
        if again != bt.ast.show():
            roundtrip_bad += 1
            emit("roundtrip %r -> %r -> %r" % (pat, bt.ast.show(), again))
        lengths[len(pat)] = lengths.get(len(pat), 0) + 1
        sample = []
        for _ in range(12):
            s = gen_subject(rng)
            a = bt.search(s)
            b = pk.search(s)
            ka = None if a is None else a.caps
            kb = None if b is None else b.caps
            if ka == kb:
                agree += 1
            else:
                disagree += 1
                emit("DISAGREE %r on %r: %s vs %s" % (pat, s, ka, kb))
            if a is not None:
                found += 1
                if len(sample) < 1 and a.end() > a.start():
                    sample.append("%r -> %s" % (s, a.describe()))
        bt_steps += bt.steps
        pk_steps += pk.steps
        if t < 40:
            emit("%3d %-30s prog=%-3d %s" % (t, pat, len(pk.prog), sample[0] if sample else "-"))
    emit("agree=%d disagree=%d matched=%d roundtrip_bad=%d" % (agree, disagree, found, roundtrip_bad))
    emit("backtrack steps=%d pike steps=%d" % (bt_steps, pk_steps))
    keys = sorted(lengths.keys())
    emit("pattern lengths: " + " ".join(["%d:%d" % (k, lengths[k]) for k in keys]))


def regex_stream_tokenizer():
    section("1d. regex: a tokenizer built from alternation")
    spec = [
        ["num", r"\d+(?:\.\d+)?"],
        ["name", r"[A-Za-z_]\w*"],
        ["op", r"==|!=|<=|>=|[-+*/=<>()]"],
        ["ws", r"\s+"],
        ["bad", r"."],
    ]
    pats = [[kind, PikeMatcher(p)] for kind, p in spec]

    def tokens(src):
        pos = 0
        while pos < len(src):
            best = None
            for entry in pats:
                caps = entry[1].match_at(src, pos)
                if caps is not None and (best is None or caps[1] > best[1]):
                    best = [entry[0], caps[1]]
            if best[0] != "ws":
                yield [best[0], src[pos:best[1]]]
            pos = best[1]

    for src in ["x = 3.25 * (y1 + 42)", "if a<=b != c >= 10.5 then", "total_2 = price*qty / 100 @ end"]:
        parts = ["%s:%s" % (tk[0], tk[1]) for tk in tokens(src)]
        emit(src)
        emit("  " + " ".join(parts))


# ---------------------------------------------------------------------------------------------------------------
# 2. Markdown to HTML
# ---------------------------------------------------------------------------------------------------------------

def html_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def slugify(text):
    out = []
    for c in text.lower():
        if c in "abcdefghijklmnopqrstuvwxyz0123456789":
            out.append(c)
        elif c == " " or c == "-":
            if out and out[-1] != "-":
                out.append("-")
        elif ord(c) >= 128:
            out.append(c)
    return "".join(out).strip("-")


def indent_of(line):
    return len(line) - len(line.lstrip(" "))


def list_marker(line):
    """[indent, ordered, content] for a list item line, else None."""
    ind = indent_of(line)
    rest = line[ind:]
    if rest[:2] in ("- ", "* ", "+ "):
        return [ind, False, rest[2:]]
    k = 0
    while k < len(rest) and is_digit(rest[k]):
        k += 1
    if k > 0 and rest[k:k + 2] == ". ":
        return [ind, True, rest[k + 2:]]
    return None


def split_row(line):
    t = line.strip()
    if t.startswith("|"):
        t = t[1:]
    if t.endswith("|"):
        t = t[:-1]
    return [c.strip() for c in t.split("|")]


def is_table_rule(line):
    cells = split_row(line)
    if not cells:
        return False
    for c in cells:
        body = c.strip(":")
        if len(body) < 1 or body.strip("-") != "":
            return False
    return True


class MarkdownRenderer:
    def __init__(self):
        self.headings = []
        self.stats = {}

    def count(self, what):
        self.stats[what] = self.stats.get(what, 0) + 1

    def render(self, text):
        return "\n".join(self.blocks(text.split("\n")))

    def heading(self, level, text):
        slug = slugify(text)
        self.headings.append([level, text, slug])
        return '<h%d id="%s">%s</h%d>' % (level, slug, self.inline(text), level)

    def starts_block(self, lines, i):
        line = lines[i]
        t = line.strip()
        if t == "" or t.startswith("```") or t.startswith(">") or t.startswith("#"):
            return True
        if t in ("---", "***"):
            return True
        if list_marker(line) is not None:
            return True
        if t.startswith("|") and i + 1 < len(lines) and is_table_rule(lines[i + 1]):
            return True
        return False

    def blocks(self, lines):
        out = []
        i = 0
        n = len(lines)
        while i < n:
            line = lines[i]
            t = line.strip()
            if t == "":
                i += 1
                continue
            if t.startswith("```"):
                lang = t[3:].strip()
                j = i + 1
                code = []
                while j < n and not lines[j].strip().startswith("```"):
                    code.append(lines[j])
                    j += 1
                attr = ' class="language-%s"' % lang if lang else ""
                out.append("<pre><code%s>%s</code></pre>" % (attr, html_escape("\n".join(code))))
                self.count("code")
                i = j + 1
                continue
            if t.startswith("#"):
                level = len(t) - len(t.lstrip("#"))
                if level <= 6 and t[level:level + 1] == " ":
                    out.append(self.heading(level, t[level + 1:].strip().rstrip("#").strip()))
                    self.count("h%d" % level)
                    i += 1
                    continue
            if t in ("---", "***"):
                out.append("<hr />")
                i += 1
                continue
            if t.startswith(">"):
                inner = []
                while i < n and lines[i].strip().startswith(">"):
                    q = lines[i].strip()[1:]
                    inner.append(q[1:] if q.startswith(" ") else q)
                    i += 1
                out.append("<blockquote>\n" + "\n".join(self.blocks(inner)) + "\n</blockquote>")
                self.count("quote")
                continue
            if list_marker(line) is not None:
                res = self.list_block(lines, i)
                out.append(res[0])
                i = res[1]
                continue
            if t.startswith("|") and i + 1 < n and is_table_rule(lines[i + 1]):
                res = self.table(lines, i)
                out.append(res[0])
                i = res[1]
                continue
            para = [t]
            i += 1
            while i < n and not self.starts_block(lines, i):
                para.append(lines[i].strip())
                i += 1
            out.append("<p>" + self.inline(" ".join(para)) + "</p>")
            self.count("p")
        return out

    def list_block(self, lines, i):
        first = list_marker(lines[i])
        base = first[0]
        ordered = first[1]
        tag = "ol" if ordered else "ul"
        items = []
        n = len(lines)
        while i < n:
            mk = list_marker(lines[i])
            if mk is None or mk[0] != base or mk[1] != ordered:
                break
            text = [mk[2].strip()]
            i += 1
            sub = []
            while i < n and lines[i].strip() != "" and indent_of(lines[i]) > base:
                if list_marker(lines[i]) is None and not sub:
                    text.append(lines[i].strip())
                else:
                    sub.append(lines[i])
                i += 1
            html = "<li>" + self.inline(" ".join(text))
            if sub:
                cut = min([indent_of(s) for s in sub])
                html += "\n" + "\n".join(self.blocks([s[cut:] for s in sub])) + "\n"
            items.append(html + "</li>")
            self.count("li")
        self.count(tag)
        return ["<%s>\n%s\n</%s>" % (tag, "\n".join(items), tag), i]

    def table(self, lines, i):
        head = split_row(lines[i])
        aligns = []
        for c in split_row(lines[i + 1]):
            left = c.startswith(":")
            right = c.endswith(":")
            if left and right:
                aligns.append("center")
            elif right:
                aligns.append("right")
            elif left:
                aligns.append("left")
            else:
                aligns.append("")
        i += 2
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            rows.append(split_row(lines[i]))
            i += 1

        def cell(tag, idx, text):
            al = aligns[idx] if idx < len(aligns) else ""
            style = ' style="text-align:%s"' % al if al else ""
            return "<%s%s>%s</%s>" % (tag, style, self.inline(text), tag)
        out = ["<table>", "<thead>", "<tr>" + "".join([cell("th", k, h) for k, h in enumerate(head)]) + "</tr>",
               "</thead>", "<tbody>"]
        for r in rows:
            r = r + [""] * (len(head) - len(r))
            out.append("<tr>" + "".join([cell("td", k, r[k]) for k in range(len(head))]) + "</tr>")
        out.append("</tbody>")
        out.append("</table>")
        self.count("table")
        return ["\n".join(out), i]

    def inline(self, text):
        out = []
        i = 0
        n = len(text)
        while i < n:
            c = text[i]
            if c == "\\" and i + 1 < n and text[i + 1] in "\\`*_[]()#|":
                out.append(html_escape(text[i + 1]))
                i += 2
                continue
            if c == "`":
                j = text.find("`", i + 1)
                if j > i:
                    out.append("<code>" + html_escape(text[i + 1:j]) + "</code>")
                    self.count("code_span")
                    i = j + 1
                    continue
            if c == "[":
                mid = text.find("](", i)
                close = text.find(")", mid + 2) if mid > 0 else -1
                if mid > i and close > mid:
                    label = text[i + 1:mid]
                    url = text[mid + 2:close]
                    title = ""
                    if ' "' in url:
                        pieces = url.split(' "', 1)
                        url = pieces[0]
                        title = ' title="%s"' % html_escape(pieces[1].rstrip('"'))
                    out.append('<a href="%s"%s>%s</a>' % (html_escape(url), title, self.inline(label)))
                    self.count("link")
                    i = close + 1
                    continue
            mark = text[i:i + 2]       # not text.startswith("**", i): zen's startswith takes no start
            if mark == "**" or mark == "__":
                j = text.find(mark, i + 2)
                if j > i + 2:
                    out.append("<strong>" + self.inline(text[i + 2:j]) + "</strong>")
                    self.count("strong")
                    i = j + 2
                    continue
            if c == "*" or c == "_":
                j = text.find(c, i + 1)
                if j > i + 1 and text[i + 1] != " ":
                    out.append("<em>" + self.inline(text[i + 1:j]) + "</em>")
                    self.count("em")
                    i = j + 1
                    continue
            out.append(html_escape(c))
            i += 1
        return "".join(out)


MARKDOWN_DOC = """# Manual do *textkit*

O **textkit** junta um motor de expressões regulares, um conversor de Markdown e um paginador.
Esta linha continua o mesmo parágrafo, com `código <b>` e um [link](https://example.org/a?b=1&c=2 "Exemplo").

## Instalação & uso

1. Copie o ficheiro `textkit.py`.
2. Corra com o **zen** e com o *CPython*:
   - `python3 textkit.py > a`
   - `zen textkit.py > b`
     - compare com `diff a b`
     - espere *zero* linhas
3. Leia o relatório no fim.

- item solto com \\*asteriscos\\* escapados
- item com __negrito__ e _ênfase_ e um [link interno](#tabelas)
  que continua na linha seguinte

### Código

```python
def soma(xs):
    total = 0
    for x in xs:
        total += x   # "x" < 10 & x > 0
    return total
```

```
sem linguagem: <tag attr="v">
```

> Citação com **força**.
> Segunda linha da citação.
>
> > Citação dentro de citação, com `x < y`.
>
> - lista dentro da citação
> - outra entrada

---

## Tabelas

| Nome | Quantidade | Preço |
|:-----|:----------:|------:|
| Maçã | 3 | 1.20 |
| Pão & manteiga | 12 | 0.35 |
| *Café* | 1 | `2.50` |
| incompleta |

Um parágrafo depois da tabela, com acentuação: ação, coração, órgão, pêssego.

## Casos difíceis

Um asterisco solto * não abre ênfase, nem um sublinhado_isolado.
Um `código sem fim e [colchete sem link] e (parênteses).
Entidades: 5 > 3 && "aspas" && 'plica'.

#Sem espaço não é título
####### sete cardinais também não

1. primeiro
2. segundo
   1. dois-um
   2. dois-dois
      - folha
3. terceiro
"""


def markdown_section():
    section("2. Markdown to HTML")
    md = MarkdownRenderer()
    html = md.render(MARKDOWN_DOC)
    for line in html.split("\n"):
        emit(line)
    emit("")
    emit("table of contents:")
    for h in md.headings:
        emit("%s- [%s](#%s)" % ("  " * (h[0] - 1), h[1], h[2]))
    keys = sorted(md.stats.keys())
    emit("stats: " + ", ".join(["%s=%d" % (k, md.stats[k]) for k in keys]))
    emit("html lines=%d, '<' count=%d, '&amp;' count=%d" % (len(html.split("\n")), html.count("<"), html.count("&amp;")))


# ---------------------------------------------------------------------------------------------------------------
# 3. layout
# ---------------------------------------------------------------------------------------------------------------

LAYOUT_TEXT = ("The quick brown fox jumps over the lazy dog while the computer programmer writes a hyphenation "
               "algorithm for the typesetting system. Dynamic programming finds the breakpoints that minimize the "
               "total badness of a paragraph, an approach introduced by Knuth and Plass for the TeX program. "
               "Greedy filling is faster but leaves ragged margins, especially when an extraordinarily long "
               "word like incomprehensibilities or representational arrives near the end of a line.")

HYPHEN_PATTERNS = ("1ba 1be 1bi 1bo 1ca 1ce 1co 1da 1de 1di 1do 1ga 1ge 1gi 1go 1la 1le 1li 1lo 1ma 1me 1mi 1mo "
                   "1na 1ne 1ni 1no 1pa 1pe 1pi 1po 1ra 1re 1ri 1ro 1sa 1se 1si 1so 1ta 1te 1ti 1to 1va 1ve 1vi "
                   "2bl 2br 2ch 2cl 2cr 2ph 2pl 2pr 2sh 2th 2tr 2gr "
                   "hy3ph he2n hena4 hen5at 1tio n2at o2n 2io pro1 1gram gram5 ram1m com1p 1put 1ter "
                   "al1go go1r ri1thm 3sion s2s 4ing x3t ex1t 1tion ty1p ypo2 5tic 1ly 2ss 2st 2sm 2ll 2mm "
                   "ra3o pa1ra ty2pe se2t 1men 1sen 1ble 2nc 2ng 2nd 2rd 2rs 2rt 2rk 2lk").split()


class Hyphenator:
    def __init__(self, patterns):
        self.table = {}
        for pat in patterns:
            letters = "".join([c for c in pat if not is_digit(c)])
            points = [0] * (len(letters) + 1)
            k = 0
            for c in pat:
                if is_digit(c):
                    points[k] = int(c)
                else:
                    k += 1
            self.table[letters] = points
        self.cache = {}

    def points(self, word):
        w = "." + word.lower() + "."
        best = [0] * (len(w) + 1)
        for i in range(len(w)):
            for j in range(i + 1, min(len(w), i + 6) + 1):
                pts = self.table.get(w[i:j])
                if pts is not None:
                    for k, v in enumerate(pts):
                        if v > best[i + k]:
                            best[i + k] = v
        return best

    def split(self, word):
        """Pieces of the word between allowed hyphen points (at least 2 letters before, 3 after)."""
        got = self.cache.get(word)
        if got is not None:
            return got
        if len(word) < 5 or not word.isalpha():
            self.cache[word] = [word]
            return [word]
        best = self.points(word)
        pieces = []
        start = 0
        for pos in range(2, len(word) - 2):
            if best[pos + 1] % 2 == 1 and pos - start >= 2:
                pieces.append(word[start:pos])
                start = pos
        pieces.append(word[start:])
        self.cache[word] = pieces
        return pieces

    def show(self, word):
        return "-".join(self.split(word))


def greedy_lines(words, width):
    lines = []
    cur = []
    used = 0
    for w in words:
        extra = len(w) + (1 if cur else 0)
        if cur and used + extra > width:
            lines.append(cur)
            cur = [w]
            used = len(w)
        else:
            cur.append(w)
            used += extra
    if cur:
        lines.append(cur)
    return lines


def greedy_hyphen_lines(words, width, hyph):
    lines = []
    cur = []
    used = 0
    queue = list(words)
    q = 0
    while q < len(queue):
        w = queue[q]
        q += 1
        extra = len(w) + (1 if cur else 0)
        if not cur or used + extra <= width:
            cur.append(w)
            used += extra
            continue
        room = width - used - 1
        pieces = hyph.split(w.rstrip(".,"))
        tail = w[len(w.rstrip(".,")):]
        took = 0
        acc = ""
        for k in range(1, len(pieces)):
            cand = "".join(pieces[:k])
            if len(cand) + 1 <= room:
                acc = cand
                took = k
        if took > 0:
            cur.append(acc + "-")
            queue = queue[:q] + ["".join(pieces[took:]) + tail] + queue[q:]
        else:
            q -= 1
        lines.append(cur)
        cur = []
        used = 0
    if cur:
        lines.append(cur)
    return lines


def knuth_plass_lines(words, width):
    """Minimum sum of squared slack over all lines but the last (a word longer than width gets its own line)."""
    n = len(words)
    inf = 10 ** 15
    best = [inf] * (n + 1)
    nxt = [n] * (n + 1)
    best[n] = 0
    for i in range(n - 1, -1, -1):
        length = -1
        for j in range(i + 1, n + 1):
            length += len(words[j - 1]) + 1
            if length > width and j > i + 1:
                break
            if j == n:
                cost = 0
            else:
                slack = max(0, width - length)
                cost = slack * slack
            if cost + best[j] < best[i]:
                best[i] = cost + best[j]
                nxt[i] = j
    lines = []
    i = 0
    while i < n:
        lines.append(words[i:nxt[i]])
        i = nxt[i]
    return [lines, best[0]]


def badness(lines, width):
    total = 0
    for ln in lines[:-1]:
        slack = width - len(" ".join(ln))
        total += slack * slack
    return total


def justify(line_words, width, last):
    if last or len(line_words) == 1:
        return " ".join(line_words).ljust(width)
    gaps = len(line_words) - 1
    spaces = width - sum([len(w) for w in line_words])
    base = spaces // gaps
    extra = spaces % gaps
    out = ""
    for k, w in enumerate(line_words):
        out += w
        if k < gaps:
            out += " " * (base + (1 if k < extra else 0))
    return out


def render_box(lines, width, title):
    emit("+" + ("-" * (width + 2)) + "+  " + title)
    for k, ln in enumerate(lines):
        emit("| " + justify(ln, width, k == len(lines) - 1) + " |")
    emit("+" + ("-" * (width + 2)) + "+")


def columns(lines, ncols, width, gap=" | "):
    per = (len(lines) + ncols - 1) // ncols
    cols = [lines[c * per:(c + 1) * per] for c in range(ncols)]
    out = []
    for r in range(per):
        cells = []
        for c in cols:
            cells.append(c[r].ljust(width) if r < len(c) else " " * width)
        out.append(gap.join(cells).rstrip())
    return out


def layout_section():
    section("3. layout: greedy, minimum raggedness, hyphenation, columns")
    words = LAYOUT_TEXT.split()
    emit("%d words, longest %r" % (len(words), max(words, key=len)))
    for width in [30, 42]:
        g = greedy_lines(words, width)
        res = knuth_plass_lines(words, width)
        kp = res[0]
        render_box(g, width, "greedy width=%d lines=%d badness=%d" % (width, len(g), badness(g, width)))
        render_box(kp, width, "knuth-plass width=%d lines=%d badness=%d (dp=%d)" % (width, len(kp), badness(kp, width), res[1]))
    hyph = Hyphenator(HYPHEN_PATTERNS)
    emit("hyphenation table: %d patterns" % len(hyph.table))
    samples = ["hyphenation", "computer", "programming", "algorithm", "typesetting", "extraordinarily",
               "representational", "incomprehensibilities", "dynamic", "paragraph", "breakpoints", "minimize",
               "especially", "presentation", "Knuth", "TeX", "procrastination"]
    for w in samples:
        emit("  %-22s %s" % (w, hyph.show(w)))
    for width in [24, 30]:
        hl = greedy_hyphen_lines(words, width, hyph)
        render_box(hl, width, "greedy+hyphen width=%d lines=%d badness=%d" % (width, len(hl), badness(hl, width)))
    narrow = [" ".join(ln) for ln in knuth_plass_lines(words, 22)[0]]
    emit("three columns of width 22:")
    for row in columns(narrow, 3, 22):
        emit(row)
    emit("centered and right aligned:")
    for ln in greedy_lines("a small poem to test center and right alignment".split(), 16):
        t = " ".join(ln)
        emit("[%s] [%s] [%s]" % (t.center(18), t.rjust(18), "{:^18}".format(t)))


# ---------------------------------------------------------------------------------------------------------------
# 4. diff
# ---------------------------------------------------------------------------------------------------------------

def lcs_script(a, b):
    n = len(a)
    m = len(b)
    table = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        row = table[i]
        below = table[i + 1]
        for j in range(m - 1, -1, -1):
            if a[i] == b[j]:
                row[j] = below[j + 1] + 1
            else:
                row[j] = max(below[j], row[j + 1])
    ops = []
    i = 0
    j = 0
    while i < n and j < m:
        if a[i] == b[j]:
            ops.append(["=", a[i]])
            i += 1
            j += 1
        elif table[i + 1][j] >= table[i][j + 1]:
            ops.append(["-", a[i]])
            i += 1
        else:
            ops.append(["+", b[j]])
            j += 1
    while i < n:
        ops.append(["-", a[i]])
        i += 1
    while j < m:
        ops.append(["+", b[j]])
        j += 1
    return ops


def myers_script(a, b):
    """Myers O(ND): keeps each round's V (a dict from diagonal to x) and walks them back."""
    n = len(a)
    m = len(b)
    v = {1: 0}
    trace = []
    d_final = -1
    for d in range(n + m + 1):
        trace.append(dict(v))
        for k in range(-d, d + 1, 2):
            if k == -d or (k != d and v.get(k - 1, -1) < v.get(k + 1, -1)):
                x = v.get(k + 1, 0)
            else:
                x = v.get(k - 1, 0) + 1
            y = x - k
            while x < n and y < m and a[x] == b[y]:
                x += 1
                y += 1
            v[k] = x
            if x >= n and y >= m:
                d_final = d
                break
        if d_final >= 0:
            break
    ops = []
    x = n
    y = m
    for d in range(d_final, 0, -1):
        vd = trace[d]
        k = x - y
        if k == -d or (k != d and vd.get(k - 1, -1) < vd.get(k + 1, -1)):
            pk = k + 1
        else:
            pk = k - 1
        px = vd.get(pk, 0)
        py = px - pk
        while x > px and y > py:
            ops.append(["=", a[x - 1]])
            x -= 1
            y -= 1
        if x == px:
            ops.append(["+", b[y - 1]])
            y -= 1
        else:
            ops.append(["-", a[x - 1]])
            x -= 1
    while x > 0 and y > 0:
        ops.append(["=", a[x - 1]])
        x -= 1
        y -= 1
    ops.reverse()
    return [ops, d_final]


def hunks(ops, context=3):
    """Yields hunks as [a_start, a_len, b_start, b_len, lines] (starts are 1-based)."""
    changes = [k for k, op in enumerate(ops) if op[0] != "="]
    if not changes:
        return
    groups = []
    start = changes[0]
    end = changes[0]
    for c in changes[1:]:
        if c - end > 2 * context:
            groups.append([start, end])
            start = c
        end = c
    groups.append([start, end])
    apos = [0] * (len(ops) + 1)
    bpos = [0] * (len(ops) + 1)
    for k, op in enumerate(ops):
        apos[k + 1] = apos[k] + (0 if op[0] == "+" else 1)
        bpos[k + 1] = bpos[k] + (0 if op[0] == "-" else 1)
    for g in groups:
        lo = max(0, g[0] - context)
        hi = min(len(ops), g[1] + context + 1)
        lines = []
        for op in ops[lo:hi]:
            lines.append((" " if op[0] == "=" else op[0]) + op[1])
        alen = apos[hi] - apos[lo]
        blen = bpos[hi] - bpos[lo]
        yield [apos[lo] + (1 if alen else 0), alen, bpos[lo] + (1 if blen else 0), blen, lines]


def unified(a_name, b_name, a, b):
    ops = lcs_script(a, b)
    out = ["--- " + a_name, "+++ " + b_name]
    for h in hunks(ops):
        out.append("@@ -{},{} +{},{} @@".format(h[0], h[1], h[2], h[3]))
        out += h[4]
    return out


def apply_ops(ops):
    return [op[1] for op in ops if op[0] != "-"]


DIFF_A = """[servidor]
porta = 8080
anfitrião = localhost
registo = info
# comentário antigo
tempo_limite = 30

[base_de_dados]
nome = produção
utilizador = admin
senha = segredo
réplicas = 2

[cache]
tamanho = 128
política = lru
expira = 600
compressão = sim
""".split("\n")

DIFF_B = """[servidor]
porta = 9090
anfitrião = localhost
registo = debug
tempo_limite = 30
ligações_max = 100

[base_de_dados]
nome = produção
utilizador = admin
senha = segredo
réplicas = 3

[cache]
tamanho = 256
política = lru
expira = 600
compressão = sim
[extra]
ativo = não
""".split("\n")


def diff_section():
    section("4. diff: LCS and Myers")
    for line in unified("config.antes", "config.depois", DIFF_A, DIFF_B):
        emit(line)
    lcs = lcs_script(DIFF_A, DIFF_B)
    res = myers_script(DIFF_A, DIFF_B)
    my = res[0]
    edits_lcs = len([op for op in lcs if op[0] != "="])
    edits_my = len([op for op in my if op[0] != "="])
    emit("lcs edits=%d myers D=%d myers edits=%d applies: lcs=%s myers=%s" % (
        edits_lcs, res[1], edits_my, apply_ops(lcs) == DIFF_B, apply_ops(my) == DIFF_B))
    emit("character diffs (Myers on letters):")
    pairs = [["kitten", "sitting"], ["intention", "execution"], ["abcabba", "cbabac"], ["", "abc"], ["same", "same"],
             ["ação", "acção"], ["programação", "programar"]]
    for p in pairs:
        r = myers_script(uchars(p[0]), uchars(p[1]))
        marks = "".join([("" if op[0] == "=" else op[0]) + op[1] if op[0] != "=" else op[1] for op in r[0]])
        emit("  %s -> %s: D=%d lcs=%d %s" % (p[0], p[1], r[1], len([o for o in r[0] if o[0] == "="]), marks))
    rng = LCG(77)
    bad = 0
    total_d = 0
    for t in range(150):
        a = [rng.pick("abcde") for _ in range(rng.below(14))]
        b = list(a)
        for _ in range(rng.below(6)):
            kind = rng.below(3)
            pos = rng.below(len(b) + 1)
            if kind == 0:
                b = b[:pos] + [rng.pick("abcxy")] + b[pos:]
            elif kind == 1 and b:
                b.pop(min(pos, len(b) - 1))
            elif b:
                b[min(pos, len(b) - 1)] = rng.pick("xyz")
        l1 = lcs_script(a, b)
        m1 = myers_script(a, b)
        e1 = len([o for o in l1 if o[0] != "="])
        if e1 != m1[1] or apply_ops(l1) != b or apply_ops(m1[0]) != b:
            bad += 1
            emit("MISMATCH %s %s" % ("".join(a), "".join(b)))
        total_d += m1[1]
    emit("150 random pairs: mismatches=%d total D=%d" % (bad, total_d))


# ---------------------------------------------------------------------------------------------------------------
# 5. word frequency
# ---------------------------------------------------------------------------------------------------------------

FREQ_TEXT = """A ação do coração não é uma questão de razão. O coração tem razões que a razão desconhece,
e a razão, por sua vez, tem ações que o coração não entende. Na estação de comboios, a multidão
esperava a ligação para o norte; a ligação atrasou, a multidão esperou, e a estação ficou cheia.
O pão e o café da manhã eram simples: pão com manteiga, café sem açúcar, e uma maçã.
Programação é a arte de explicar a uma máquina o que o programador quer; a máquina não tem razão,
tem instruções. Instruções claras, programas claros, máquinas felizes. Fim."""

PUNCT = ".,;:!?\"'()"


def words_of(text):
    for raw in text.split():
        w = raw.strip(PUNCT)
        if not w:
            continue
        if "A" <= w[0] <= "Z":
            w = w[0].lower() + w[1:]
        yield w


class FreqReport:
    def __init__(self, text):
        self.words = list(words_of(text))
        self.counts = {}
        self.first = {}
        self.pairs = {}
        prev = None
        for idx, w in enumerate(self.words):
            self.counts[w] = self.counts.get(w, 0) + 1
            if w not in self.first:
                self.first[w] = idx
            if prev is not None:
                key = (prev, w)
                self.pairs[key] = self.pairs.get(key, 0) + 1
            prev = w

    def rows(self, order):
        items = list(self.counts.items())
        if order == "count":
            items.sort(key=lambda kv: (-kv[1], kv[0]))
        elif order == "alpha":
            items.sort(key=lambda kv: kv[0])
        elif order == "length":
            items = sorted(items, key=lambda kv: (-ulen(kv[0]), kv[0]))
        elif order == "first":
            items.sort(key=lambda kv: self.first[kv[0]])
        elif order == "reverse-count":
            items = sorted(items, key=lambda kv: kv[1], reverse=True)
        return items


def freq_section():
    section("5. word frequency")
    rep = FreqReport(FREQ_TEXT)
    emit("words=%d distinct=%d pairs=%d" % (len(rep.words), len(rep.counts), len(rep.pairs)))
    for order in ["count", "alpha", "length", "first", "reverse-count"]:
        rows = rep.rows(order)
        emit("by %s:" % order)
        line = []
        for kv in rows[:14]:
            line.append("%s=%d" % (kv[0], kv[1]))
        emit("  " + " ".join(line))
    top = sorted(rep.pairs.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))[:8]
    emit("top pairs: " + "; ".join(["%s %s (%d)" % (kv[0][0], kv[0][1], kv[1]) for kv in top]))
    accented = sorted(set([w for w in rep.counts if not is_ascii(w)]))
    emit("accented words (%d): %s" % (len(accented), " ".join(accented)))
    by_len = {}
    for w in rep.counts:
        by_len.setdefault(ulen(w), []).append(w)
    for n in sorted(by_len):
        emit("  %2d letters: %s" % (n, ", ".join(sorted(by_len[n]))))
    endings = {}
    for w in rep.counts:
        for suf in ["ção", "ções", "ão", "s"]:
            if w.endswith(suf):
                endings[suf] = endings.get(suf, 0) + 1
                break
    emit("endings: " + ", ".join(["{}={}".format(k, endings.get(k, 0)) for k in ["ção", "ções", "ão", "s"]]))
    total = sum(rep.counts.values())
    emit("{:<12}|{:>6}|{:>8}".format("word", "count", "share"))
    for kv in rep.rows("count")[:6]:
        emit("{}|{:>6}|{:>7.2%}".format(upad(kv[0] if is_ascii(kv[0]) else kv[0] + "*", 12), kv[1], kv[1] / total))
    caps = [w.upper() for w in rep.counts if is_ascii(w)][:10]
    emit("ascii upper: " + " ".join(caps))
    vowels = {}
    for w in rep.words:
        for c in w:
            if c in "aeiou":
                vowels[c] = vowels.get(c, 0) + 1
    emit("ascii vowels: " + " ".join(["%s:%d" % (v, vowels.get(v, 0)) for v in "aeiou"]))
    lengths = [ulen(w) for w in rep.words]
    hist = {}
    for n in lengths:
        hist[n] = hist.get(n, 0) + 1
    for n in sorted(hist):
        emit("  len %2d %-28s %d" % (n, "#" * hist[n], hist[n]))
    emit("mean length %.3f, median %s" % (sum(lengths) / len(lengths), sorted(lengths)[len(lengths) // 2]))


# ---------------------------------------------------------------------------------------------------------------
# 6. a templating pass that ties it together
# ---------------------------------------------------------------------------------------------------------------

class Template:
    """{{name}}, {{name|upper}}, {{name|pad:8}}, {% for x in list %}...{% endfor %} built on the regex engine."""

    def __init__(self, src):
        self.src = src
        self.var = PikeMatcher(r"\{\{\s*(\w+)\s*(?:\|\s*(\w+)(?::(\d+))?)?\s*\}\}")
        self.loop = BacktrackMatcher(r"\{% for (\w+) in (\w+) %\}(.*?)\{% endfor %\}")

    def filters(self):
        return {
            "upper": lambda v, a: v.upper(),
            "lower": lambda v, a: v.lower(),
            "pad": lambda v, a: v.ljust(int(a or "10")),
            "count": lambda v, a: str(len(v.split())),
            "title": lambda v, a: " ".join([w[:1].upper() + w[1:] for w in v.split()]),
        }

    def fill(self, text, env):
        table = self.filters()

        def one(m):
            v = env.get(m.group(1))
            if v is None:
                return "?" + m.group(1) + "?"
            v = str(v)
            f = m.group(2)
            if f is not None:
                fn = table.get(f)
                if fn is None:
                    return "!" + f + "!"
                v = fn(v, m.group(3))
            return v
        return self.var.sub(one, text)

    def render(self, env):
        def expand_loop(m):
            name = m.group(1)
            seq = env.get(m.group(2)) or []
            body = m.group(3)
            parts = []
            for idx, item in enumerate(seq):
                local = dict(env)
                local[name] = item
                local["index"] = idx + 1
                parts.append(self.fill(body, local))
            return "".join(parts)
        return self.fill(self.loop.sub(expand_loop, self.src), env)


def template_section():
    section("6. templates on the regex engine")
    t = Template("Olá {{user|title}}! Tens {{n}} mensagens de {{ origin | upper }}.{% for m in msgs %} [{{index}}:{{m|pad:6}}]{% endfor %} Fim{{missing}}{{n|nope}}.")
    emit(t.render({"user": "ana maria", "n": 3, "origin": "servidor", "msgs": ["oi", "agenda", "cafe"]}))
    emit(t.render({"user": "rui", "n": 0, "origin": "local", "msgs": []}))
    rows = [["maçã", 3, 1.2], ["pão", 12, 0.35], ["leite", 2, 0.89]]
    for r in rows:
        emit("%s x%3d @ %6.2f = %7.3f | %s" % (upad(r[0], 8), r[1], r[2], r[1] * r[2],
                                                f"{r[1] * r[2]:>8.2f}"))


# ---------------------------------------------------------------------------------------------------------------
# 7. accented text: only what does not depend on bytes vs code points
# ---------------------------------------------------------------------------------------------------------------

def utitle(text):
    """str.title() by hand. zen's title() takes each byte of a UTF-8 letter as a word break ("ação" -> "AçãO")."""
    out = []
    prev_letter = False
    for c in text:
        letter = ("a" <= c <= "z") or ("A" <= c <= "Z") or ord(c) >= 128
        if letter and not prev_letter and "a" <= c <= "z":
            c = c.upper()
        elif letter and prev_letter and "A" <= c <= "Z":
            c = c.lower()
        out.append(c)
        prev_letter = letter
    return "".join(out)


def unicode_section():
    section("7. accented text")
    words = "ação órgão pêssego coração maçã pão café açúcar ônibus último".split()
    emit("sorted: " + " ".join(sorted(words)))
    emit("by letters then text: " + " ".join(sorted(words, key=lambda w: (ulen(w), w))))
    emit("reversed by letters: " + " ".join(["".join(reversed(uchars(w))) for w in words[:4]]))
    emit("title by hand: " + utitle("a ação do órgão público e o pêssego"))
    for w in words[:5]:
        emit("  |%s|%s|%s| %d letters, ç at %d, ã count %d, replaced %s" % (
            upad(w, 9), " " * (9 - ulen(w)) + w, "{:^9}".format(w), ulen(w), uchars(w).index("ç") if "ç" in w else -1,
            w.count("ã"), w.replace("ã", "a").replace("ç", "c")))
    joined = ", ".join(words)
    emit("split back equal: %s; find order kept: %s" % (joined.split(", ") == words,
                                                      joined.find("pão") < joined.find("café") < joined.find("último")))
    emit("ascii only upper: %s / %s" % ("pao com cafe".upper(), utitle("ultimo onibus")))


def main():
    regex_fixed_cases()
    regex_sub_cases()
    regex_crosscheck()
    regex_stream_tokenizer()
    markdown_section()
    layout_section()
    diff_section()
    freq_section()
    template_section()
    unicode_section()
    section("digest")
    print("digest %s" % DIGEST.hexdigest())


main()
