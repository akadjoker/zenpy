# A small spreadsheet engine: cells A1..Z99, formulas (tokenizer + Pratt parser), dependency graph with
# topological recalculation and cycle detection, error values, copy/paste with relative/absolute references,
# insert/delete rows, CSV, number formats, sorting, undo/redo, and a few worksheets.
# The same file runs in CPython and in zen; the output must match line by line.

import os

COLS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MAXROW = 99


class ErrVal:
    def __init__(self, code):
        self.code = code

    def __repr__(self):
        return self.code

    def __str__(self):
        return self.code


ERRS = {}
for _code in ["#DIV/0!", "#REF!", "#NAME?", "#VALUE!", "#CYCLE!", "#N/A", "#NUM!"]:
    ERRS[_code] = ErrVal(_code)


def err(code):
    return ERRS[code]


def is_err(v):
    return isinstance(v, ErrVal)


class FormulaError(Exception):
    pass


# ---------------------------------------------------------------- cell names

def key_of(col, row):
    return COLS[col] + str(row)


def split_key(key):
    return [COLS.index(key[0]), int(key[1:])]


def parse_ref(word):
    i = 0
    ac = False
    ar = False
    if i < len(word) and word[i] == "$":
        ac = True
        i += 1
    if i >= len(word) or not word[i].isalpha() or len(word[i]) != 1:
        return None
    col = COLS.find(word[i])
    if col < 0:
        return None
    i += 1
    if i < len(word) and word[i] == "$":
        ar = True
        i += 1
    digits = word[i:]
    if digits == "" or not digits.isdigit():
        return None
    row = int(digits)
    if row < 1 or row > MAXROW:
        return None
    return [col, row, ac, ar]


def ref_text(ref):
    s = ""
    if ref[2]:
        s += "$"
    s += COLS[ref[0]]
    if ref[3]:
        s += "$"
    return s + str(ref[1])


# ---------------------------------------------------------------- tokenizer

class Tok:
    def __init__(self, kind, text, pos):
        self.kind = kind
        self.text = text
        self.pos = pos

    def __repr__(self):
        return "%s:%s" % (self.kind, self.text)


def tokenize(src):
    toks = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c == " ":
            i += 1
            continue
        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            j = i
            while j < n and (src[j].isdigit() or src[j] == "."):
                j += 1
            if j < n and (src[j] == "e" or src[j] == "E"):
                k = j + 1
                if k < n and (src[k] == "+" or src[k] == "-"):
                    k += 1
                if k < n and src[k].isdigit():
                    while k < n and src[k].isdigit():
                        k += 1
                    j = k
            text = src[i:j]
            if text.count(".") > 1:
                raise FormulaError("bad number %r at %d" % (text, i))
            toks.append(Tok("num", text, i))
            i = j
        elif c == '"':
            j = i + 1
            buf = []
            closed = False
            while j < n:
                if src[j] == '"':
                    if j + 1 < n and src[j + 1] == '"':
                        buf.append('"')
                        j += 2
                        continue
                    closed = True
                    break
                buf.append(src[j])
                j += 1
            if not closed:
                raise FormulaError("unterminated string at %d" % i)
            toks.append(Tok("str", "".join(buf), i))
            i = j + 1
        elif c == "$" or c.isalpha() or c == "#":
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] == "$" or src[j] == "_"
                             or (c == "#" and (src[j] == "/" or src[j] == "!" or src[j] == "?"))):
                j += 1
            word = src[i:j].upper()
            if c == "#":
                toks.append(Tok("err", word, i))
            elif parse_ref(word) is not None:
                toks.append(Tok("ref", word, i))
            elif j < n and src[j] == "(":
                toks.append(Tok("func", word, i))
            else:
                toks.append(Tok("name", word, i))
            i = j
        elif c == "<" or c == ">":
            two = src[i:i + 2]
            if two == "<=" or two == ">=" or two == "<>":
                toks.append(Tok("op", two, i))
                i += 2
            else:
                toks.append(Tok("op", c, i))
                i += 1
        elif c in "+-*/^&=(),:%":
            toks.append(Tok("op", c, i))
            i += 1
        else:
            raise FormulaError("bad character %r at %d" % (c, i))
    toks.append(Tok("end", "", n))
    return toks


# ---------------------------------------------------------------- Pratt parser

BINARY_BP = {"=": 10, "<>": 10, "<": 10, ">": 10, "<=": 10, ">=": 10, "&": 20, "+": 30, "-": 30,
             "*": 40, "/": 40, "^": 50}
PREFIX_BP = 60


class Parser:
    def __init__(self, toks):
        self.toks = toks
        self.pos = 0

    def peek(self):
        return self.toks[self.pos]

    def advance(self):
        t = self.toks[self.pos]
        self.pos += 1
        return t

    def expect(self, text):
        t = self.advance()
        if t.kind != "op" or t.text != text:
            raise FormulaError("expected %r at %d, got %r" % (text, t.pos, t.text))

    def lbp(self, t):
        if t.kind != "op":
            return 0
        if t.text == "%":
            return 70
        return BINARY_BP.get(t.text, 0)

    def parse_all(self):
        node = self.expr(0)
        if self.peek().kind != "end":
            raise FormulaError("unexpected %r at %d" % (self.peek().text, self.peek().pos))
        return node

    def expr(self, rbp):
        t = self.advance()
        left = self.nud(t)
        while True:
            t = self.peek()
            bp = self.lbp(t)
            if bp <= rbp:
                break
            self.advance()
            left = self.led(t, left)
        return left

    def nud(self, t):
        if t.kind == "num":
            return ["num", float(t.text)]
        if t.kind == "str":
            return ["str", t.text]
        if t.kind == "err":
            return ["err", t.text]
        if t.kind == "ref":
            ref = parse_ref(t.text)
            if self.peek().kind == "op" and self.peek().text == ":":
                self.advance()
                t2 = self.advance()
                if t2.kind != "ref":
                    raise FormulaError("range needs a cell after ':' at %d" % t2.pos)
                return ["range", ref, parse_ref(t2.text)]
            return ["ref", ref]
        if t.kind == "name":
            if t.text == "TRUE":
                return ["bool", True]
            if t.text == "FALSE":
                return ["bool", False]
            return ["name", t.text]
        if t.kind == "func":
            self.expect("(")
            args = []
            if not (self.peek().kind == "op" and self.peek().text == ")"):
                args.append(self.expr(0))
                while self.peek().kind == "op" and self.peek().text == ",":
                    self.advance()
                    args.append(self.expr(0))
            self.expect(")")
            return ["call", t.text, args]
        if t.kind == "op" and t.text == "(":
            inner = self.expr(0)
            self.expect(")")
            return ["paren", inner]
        if t.kind == "op" and (t.text == "-" or t.text == "+"):
            operand = self.expr(PREFIX_BP)
            if t.text == "+":
                return operand
            return ["neg", operand]
        raise FormulaError("unexpected %r at %d" % (t.text, t.pos))

    def led(self, t, left):
        if t.text == "%":
            return ["pct", left]
        bp = BINARY_BP[t.text]
        if t.text == "^":
            right = self.expr(bp - 1)
        else:
            right = self.expr(bp)
        return ["bin", t.text, left, right]


def parse_formula(text):
    return Parser(tokenize(text)).parse_all()


def strip_parens(node):
    if node[0] == "paren":
        return strip_parens(node[1])
    if node[0] == "bin":
        return ["bin", node[1], strip_parens(node[2]), strip_parens(node[3])]
    if node[0] == "neg" or node[0] == "pct":
        return [node[0], strip_parens(node[1])]
    if node[0] == "call":
        return ["call", node[1], [strip_parens(a) for a in node[2]]]
    return node


# ---------------------------------------------------------------- formatting

def fmt_general(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        if v:
            return "TRUE"
        return "FALSE"
    if is_err(v):
        return v.code
    if isinstance(v, str):
        return v
    if abs(v) < 1e15 and v == int(v):
        return "%d" % int(v)
    return "%.10g" % v


def num_literal(v):
    if abs(v) < 1e15 and v == int(v):
        return "%d" % int(v)
    return repr(v)


def unparse(node):
    return unparse_p(node)[0]


def unparse_p(node):
    k = node[0]
    if k == "num":
        return [num_literal(node[1]), 100]
    if k == "str":
        return ['"' + node[1].replace('"', '""') + '"', 100]
    if k == "bool":
        if node[1]:
            return ["TRUE", 100]
        return ["FALSE", 100]
    if k == "ref":
        return [ref_text(node[1]), 100]
    if k == "range":
        return [ref_text(node[1]) + ":" + ref_text(node[2]), 100]
    if k == "err" or k == "name":
        return [node[1], 100]
    if k == "paren":
        return ["(" + unparse(node[1]) + ")", 100]
    if k == "call":
        return [node[1] + "(" + ",".join([unparse(a) for a in node[2]]) + ")", 100]
    if k == "neg":
        inner = unparse_p(node[1])
        if inner[1] < PREFIX_BP:
            return ["-(" + inner[0] + ")", PREFIX_BP]
        return ["-" + inner[0], PREFIX_BP]
    if k == "pct":
        inner = unparse_p(node[1])
        if inner[1] < 70:
            return ["(" + inner[0] + ")%", 70]
        return [inner[0] + "%", 70]
    op = node[1]
    p = BINARY_BP[op]
    left = unparse_p(node[2])
    right = unparse_p(node[3])
    ls = left[0]
    rs = right[0]
    if op == "^":
        if left[1] <= p:
            ls = "(" + ls + ")"
        if right[1] < p:
            rs = "(" + rs + ")"
    else:
        if left[1] < p:
            ls = "(" + ls + ")"
        if right[1] <= p:
            rs = "(" + rs + ")"
    return [ls + op + rs, p]


def fmt_fixed(v, d):
    return ("%." + str(d) + "f") % v


def fmt_thousands(v, d):
    s = fmt_fixed(abs(v), d)
    dot = s.find(".")
    if dot < 0:
        ip = s
        fp = ""
    else:
        ip = s[:dot]
        fp = s[dot:]
    groups = []
    while len(ip) > 3:
        groups.insert(0, ip[-3:])
        ip = ip[:-3]
    groups.insert(0, ip)
    out = ",".join(groups) + fp
    if v < 0 and out.strip("0.,") != "":
        out = "-" + out
    return out


def fmt_pct(v, d):
    return fmt_fixed(v * 100.0, d) + "%"


def fmt_value(v, spec):
    if not isinstance(v, float) and not isinstance(v, int) or isinstance(v, bool):
        return fmt_general(v)
    if spec == "":
        return fmt_general(v)
    if spec[0] == "f":
        return fmt_fixed(v, int(spec[1:]))
    if spec[0] == ",":
        return fmt_thousands(v, int(spec[1:]))
    if spec[0] == "%":
        return fmt_pct(v, int(spec[1:]))
    if spec[0] == "g":
        return ("%." + spec[1:] + "g") % v
    if spec[0] == "$":
        return "$" + fmt_thousands(v, 2)
    return fmt_general(v)


# ---------------------------------------------------------------- values and evaluation

def to_num(v):
    if v is None:
        return 0.0
    if isinstance(v, bool):
        if v:
            return 1.0
        return 0.0
    if isinstance(v, float) or isinstance(v, int):
        return float(v)
    if isinstance(v, str):
        if v == "":
            return 0.0
        try:
            return float(v)
        except ValueError:
            return err("#VALUE!")
    return v


def to_text(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    return fmt_general(v)


def to_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        u = v.upper()
        if u == "TRUE":
            return True
        if u == "FALSE" or u == "":
            return False
        return err("#VALUE!")
    n = to_num(v)
    if is_err(n):
        return n
    return n != 0.0


def type_rank(v):
    if v is None or isinstance(v, bool):
        if v is None:
            return 0
        return 2
    if isinstance(v, str):
        return 1
    return 0


def compare(a, b):
    if a is None:
        if isinstance(b, str):
            a = ""
        else:
            a = 0.0
    if b is None:
        if isinstance(a, str):
            b = ""
        else:
            b = 0.0
    ra = type_rank(a)
    rb = type_rank(b)
    if ra != rb:
        if ra < rb:
            return -1
        return 1
    if ra == 1:
        a = a.lower()
        b = b.lower()
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def rect_keys(r1, r2):
    c0 = min(r1[0], r2[0])
    c1 = max(r1[0], r2[0])
    w0 = min(r1[1], r2[1])
    w1 = max(r1[1], r2[1])
    out = []
    for row in range(w0, w1 + 1):
        for col in range(c0, c1 + 1):
            out.append(key_of(col, row))
    return out


def node_refs(node, out):
    k = node[0]
    if k == "ref":
        out.append(key_of(node[1][0], node[1][1]))
    elif k == "range":
        for key in rect_keys(node[1], node[2]):
            out.append(key)
    elif k == "bin":
        node_refs(node[2], out)
        node_refs(node[3], out)
    elif k == "neg" or k == "pct" or k == "paren":
        node_refs(node[1], out)
    elif k == "call":
        for a in node[2]:
            node_refs(a, out)
    return out


class Sheet:
    def __init__(self, name):
        self.name = name
        self.raw = {}
        self.ast = {}
        self.vals = {}
        self.deps = {}
        self.rdeps = {}
        self.formats = {}
        self.undo_stack = []
        self.redo_stack = []
        self.evals = 0

    # ------------------------------------------------ editing
    def set_raw_nolog(self, key, text):
        if text is None or text == "":
            if key in self.raw:
                del self.raw[key]
        else:
            self.raw[key] = text

    def edit(self, pairs, label):
        change = []
        for p in pairs:
            key = p[0]
            old = self.raw.get(key)
            change.append([key, old, p[1]])
            self.set_raw_nolog(key, p[1])
        self.undo_stack.append(["cells", label, change])
        self.redo_stack = []
        return self.recalc_cells([p[0] for p in pairs])

    def set(self, key, text):
        return self.edit([[key, text]], "set " + key)

    def snapshot(self, label):
        self.undo_stack.append(["snap", label, dict(self.raw)])
        self.redo_stack = []

    def undo(self):
        if not self.undo_stack:
            return "nothing to undo"
        entry = self.undo_stack.pop()
        if entry[0] == "cells":
            for ch in reversed(entry[2]):
                self.set_raw_nolog(ch[0], ch[1])
            self.redo_stack.append(entry)
        else:
            cur = dict(self.raw)
            self.raw = dict(entry[2])
            self.redo_stack.append(["snap", entry[1], cur])
        self.recalc_all()
        return "undo " + entry[1]

    def redo(self):
        if not self.redo_stack:
            return "nothing to redo"
        entry = self.redo_stack.pop()
        if entry[0] == "cells":
            for ch in entry[2]:
                self.set_raw_nolog(ch[0], ch[2])
            self.undo_stack.append(entry)
        else:
            cur = dict(self.raw)
            self.raw = dict(entry[2])
            self.undo_stack.append(["snap", entry[1], cur])
        self.recalc_all()
        return "redo " + entry[1]

    # ------------------------------------------------ compile
    def compile_cell(self, key):
        text = self.raw.get(key)
        if text is not None and text.startswith("="):
            try:
                node = parse_formula(text[1:])
            except FormulaError as e:
                node = ["parse_error", str(e)]
            self.ast[key] = node
            refs = []
            if node[0] != "parse_error":
                node_refs(node, refs)
            uniq = []
            seen = set()
            for r in refs:
                if r not in seen:
                    seen.add(r)
                    uniq.append(r)
            self.deps[key] = uniq
        else:
            if key in self.ast:
                del self.ast[key]
            if key in self.deps:
                del self.deps[key]

    def rebuild_rdeps(self):
        self.rdeps = {}
        for key in sorted(self.deps):
            for d in self.deps[key]:
                if d not in self.rdeps:
                    self.rdeps[d] = []
                self.rdeps[d].append(key)

    def literal_value(self, key):
        text = self.raw.get(key)
        if text is None:
            return None
        if text.startswith("'"):
            return text[1:]
        try:
            return float(text)
        except ValueError:
            pass
        u = text.upper()
        if u == "TRUE":
            return True
        if u == "FALSE":
            return False
        return text

    # ------------------------------------------------ recalculation
    def topo(self, cells):
        cellset = set(cells)
        indeg = {}
        for c in cells:
            indeg[c] = 0
        for c in cells:
            for d in self.deps.get(c, []):
                if d in cellset:
                    indeg[c] += 1
        ready = sorted([c for c in cells if indeg[c] == 0], key=lambda k: [split_key(k)[1], split_key(k)[0]])
        order = []
        while ready:
            c = ready.pop(0)
            order.append(c)
            nxt = []
            for u in self.rdeps.get(c, []):
                if u in cellset:
                    indeg[u] -= 1
                    if indeg[u] == 0:
                        nxt.append(u)
            ready = sorted(ready + nxt, key=lambda k: [split_key(k)[1], split_key(k)[0]])
        stuck = sorted([c for c in cells if indeg[c] > 0])
        return [order, stuck]

    def recalc_all(self):
        self.ast = {}
        self.deps = {}
        self.vals = {}
        for key in list(self.raw.keys()):
            self.compile_cell(key)
            if key not in self.ast:
                self.vals[key] = self.literal_value(key)
        self.rebuild_rdeps()
        return self.run_order(list(self.ast.keys()))

    def in_cycle(self, c, within):
        stack = list(self.deps.get(c, []))
        seen = set()
        while stack:
            d = stack.pop()
            if d == c:
                return True
            if d in seen or d not in within:
                continue
            seen.add(d)
            stack.extend(self.deps.get(d, []))
        return False

    def run_order(self, cells):
        res = self.topo(cells)
        stuck = set(res[1])
        cyc = [c for c in res[1] if self.in_cycle(c, stuck)]
        for c in cyc:
            self.vals[c] = err("#CYCLE!")
        cycset = set(cyc)
        rest = self.topo([c for c in res[1] if c not in cycset])
        order = res[0] + rest[0]
        for c in order:
            self.vals[c] = self.eval_cell(c)
        return [order, cyc]

    def recalc_cells(self, changed):
        for key in changed:
            self.compile_cell(key)
            if key not in self.ast:
                v = self.literal_value(key)
                if v is None:
                    if key in self.vals:
                        del self.vals[key]
                else:
                    self.vals[key] = v
        self.rebuild_rdeps()
        dirty = []
        seen = set()
        queue = list(changed)
        while queue:
            c = queue.pop(0)
            if c in seen:
                continue
            seen.add(c)
            if c in self.ast:
                dirty.append(c)
            for u in self.rdeps.get(c, []):
                if u not in seen:
                    queue.append(u)
        return self.run_order(dirty)

    def eval_cell(self, key):
        node = self.ast[key]
        self.evals += 1
        if node[0] == "parse_error":
            return err("#NAME?")
        v = self.ev(node)
        if isinstance(v, list):
            return err("#VALUE!")
        return v

    def get(self, key):
        return self.vals.get(key)

    def ev(self, node):
        k = node[0]
        if k == "num" or k == "str" or k == "bool":
            return node[1]
        if k == "err":
            if node[1] in ERRS:
                return ERRS[node[1]]
            return err("#NAME?")
        if k == "name":
            return err("#NAME?")
        if k == "ref":
            return self.get(key_of(node[1][0], node[1][1]))
        if k == "range":
            return [self.get(key) for key in rect_keys(node[1], node[2])]
        if k == "paren":
            return self.ev(node[1])
        if k == "neg":
            v = to_num(self.ev(node[1]))
            if is_err(v):
                return v
            return -v
        if k == "pct":
            v = to_num(self.ev(node[1]))
            if is_err(v):
                return v
            return v / 100.0
        if k == "call":
            return self.call(node[1], node[2])
        return self.binop(node[1], self.ev(node[2]), self.ev(node[3]))

    def binop(self, op, a, b):
        if isinstance(a, list) or isinstance(b, list):
            return err("#VALUE!")
        if is_err(a):
            return a
        if is_err(b):
            return b
        if op == "&":
            return to_text(a) + to_text(b)
        if op in ["=", "<>", "<", ">", "<=", ">="]:
            c = compare(a, b)
            if op == "=":
                return c == 0
            if op == "<>":
                return c != 0
            if op == "<":
                return c < 0
            if op == ">":
                return c > 0
            if op == "<=":
                return c <= 0
            return c >= 0
        x = to_num(a)
        y = to_num(b)
        if is_err(x):
            return x
        if is_err(y):
            return y
        if op == "+":
            return x + y
        if op == "-":
            return x - y
        if op == "*":
            return x * y
        if op == "/":
            if y == 0.0:
                return err("#DIV/0!")
            return x / y
        if op == "^":
            if x == 0.0 and y < 0:
                return err("#DIV/0!")
            if x < 0 and y != int(y):
                return err("#NUM!")
            if abs(y) * len(str(int(abs(x)))) > 300:
                return err("#NUM!")
            return x ** y
        return err("#VALUE!")

    def flat(self, args):
        out = []
        for a in args:
            if a[0] == "range":
                for v in self.ev(a):
                    if v is None or isinstance(v, str) or isinstance(v, bool):
                        continue
                    out.append(v)
            else:
                out.append(to_num(self.ev(a)))
        return out

    def call(self, name, args):
        if name == "IF":
            if len(args) < 2 or len(args) > 3:
                return err("#VALUE!")
            c = to_bool(self.ev(args[0]))
            if is_err(c):
                return c
            if c:
                return self.ev(args[1])
            if len(args) == 3:
                return self.ev(args[2])
            return False
        if name in ["SUM", "AVG", "AVERAGE", "MIN", "MAX", "COUNT"]:
            if name == "COUNT":
                n = 0
                for a in args:
                    if a[0] == "range":
                        for v in self.ev(a):
                            if isinstance(v, float) or isinstance(v, int):
                                if not isinstance(v, bool):
                                    n += 1
                    else:
                        v = to_num(self.ev(a))
                        if not is_err(v):
                            n += 1
                return float(n)
            xs = self.flat(args)
            for x in xs:
                if is_err(x):
                    return x
            if name == "SUM":
                total = 0.0
                for x in xs:
                    total += x
                return total
            if not xs:
                if name == "MIN" or name == "MAX":
                    return 0.0
                return err("#DIV/0!")
            if name == "MIN":
                return min(xs)
            if name == "MAX":
                return max(xs)
            total = 0.0
            for x in xs:
                total += x
            return total / len(xs)
        vals = [self.ev(a) for a in args]
        for v in vals:
            if is_err(v):
                return v
        if name == "ROUND":
            if len(vals) != 2:
                return err("#VALUE!")
            x = to_num(vals[0])
            d = to_num(vals[1])
            if is_err(x):
                return x
            if is_err(d):
                return d
            return round(x, int(d))
        if name == "ABS":
            x = to_num(vals[0])
            if is_err(x):
                return x
            return abs(x)
        if name == "LEN":
            return float(len(to_text(vals[0])))
        if name == "UPPER":
            return to_text(vals[0]).upper()
        if name == "CONCAT":
            parts = []
            for v in vals:
                if isinstance(v, list):
                    for w in v:
                        parts.append(to_text(w))
                else:
                    parts.append(to_text(v))
            return "".join(parts)
        if name == "VLOOKUP":
            return self.vlookup(args, vals)
        return err("#NAME?")

    def vlookup(self, args, vals):
        if len(args) < 3 or args[1][0] != "range":
            return err("#VALUE!")
        keyv = vals[0]
        r1 = args[1][1]
        r2 = args[1][2]
        idx = to_num(vals[2])
        if is_err(idx):
            return idx
        idx = int(idx)
        c0 = min(r1[0], r2[0])
        c1 = max(r1[0], r2[0])
        if idx < 1 or c0 + idx - 1 > c1:
            return err("#REF!")
        exact = False
        if len(vals) > 3:
            exact = not to_bool(vals[3])
        best = None
        for row in range(min(r1[1], r2[1]), max(r1[1], r2[1]) + 1):
            v = self.get(key_of(c0, row))
            c = compare(v, keyv)
            if c == 0:
                best = row
                break
            if not exact and c < 0 and type_rank(v) == type_rank(keyv):
                best = row
        if best is None:
            return err("#N/A")
        return self.get(key_of(c0 + idx - 1, best))

    # ------------------------------------------------ rendering
    def used(self):
        maxc = 0
        maxr = 0
        for key in self.raw:
            cr = split_key(key)
            if cr[0] > maxc:
                maxc = cr[0]
            if cr[1] > maxr:
                maxr = cr[1]
        return [maxc, maxr]

    def display(self, key):
        return fmt_value(self.vals.get(key), self.formats.get(key[0], ""))

    def render(self, title):
        out = []
        size = self.used()
        widths = []
        for col in range(size[0] + 1):
            w = 1
            for row in range(1, size[1] + 1):
                w = max(w, len(self.display(key_of(col, row))))
            widths.append(w)
        out.append("== %s: %s ==" % (self.name, title))
        head = "   |"
        for col in range(size[0] + 1):
            head += " " + COLS[col].center(widths[col]) + " |"
        out.append(head)
        out.append("---+" + "+".join(["-" * (w + 2) for w in widths]) + "+")
        for row in range(1, size[1] + 1):
            line = "%2d |" % row
            for col in range(size[0] + 1):
                v = self.vals.get(key_of(col, row))
                s = self.display(key_of(col, row))
                if isinstance(v, str) or isinstance(v, bool) or v is None or is_err(v):
                    line += " " + s.ljust(widths[col]) + " |"
                else:
                    line += " " + s.rjust(widths[col]) + " |"
            out.append(line)
        for line in out:
            print(line)

    def show_formulas(self, keys):
        for key in keys:
            print("  %-4s %-34s -> %s" % (key, self.raw.get(key, ""), fmt_general(self.vals.get(key))))

    # ------------------------------------------------ structure
    def copy_range(self, src_a, src_b, dst):
        a = split_key(src_a)
        b = split_key(src_b)
        d = split_key(dst)
        dc = d[0] - min(a[0], b[0])
        dr = d[1] - min(a[1], b[1])
        pairs = []
        for key in rect_keys(a, b):
            cr = split_key(key)
            nc = cr[0] + dc
            nr = cr[1] + dr
            if nc < 0 or nc >= 26 or nr < 1 or nr > MAXROW:
                continue
            pairs.append([key_of(nc, nr), shift_raw(self.raw.get(key), dc, dr)])
        return self.edit(pairs, "paste %s:%s -> %s" % (src_a, src_b, dst))

    def insert_row(self, at):
        self.snapshot("insert row %d" % at)
        newraw = {}
        for key in self.raw:
            cr = split_key(key)
            text = rewrite_rows(self.raw[key], at, 1)
            if cr[1] >= at:
                if cr[1] + 1 <= MAXROW:
                    newraw[key_of(cr[0], cr[1] + 1)] = text
            else:
                newraw[key] = text
        self.raw = newraw
        return self.recalc_all()

    def delete_row(self, at):
        self.snapshot("delete row %d" % at)
        newraw = {}
        for key in self.raw:
            cr = split_key(key)
            if cr[1] == at:
                continue
            text = rewrite_rows(self.raw[key], at, -1)
            if cr[1] > at:
                newraw[key_of(cr[0], cr[1] - 1)] = text
            else:
                newraw[key] = text
        self.raw = newraw
        return self.recalc_all()

    def sort_range(self, a, b, keys):
        ra = split_key(a)
        rb = split_key(b)
        c0 = min(ra[0], rb[0])
        c1 = max(ra[0], rb[0])
        r0 = min(ra[1], rb[1])
        r1 = max(ra[1], rb[1])
        rows = []
        for row in range(r0, r1 + 1):
            vals = [self.vals.get(key_of(c, row)) for c in range(c0, c1 + 1)]
            raws = [self.raw.get(key_of(c, row)) for c in range(c0, c1 + 1)]
            rows.append([row, vals, raws])
        for kd in reversed(keys):
            col = kd[0] - c0
            rows.sort(key=lambda r: sort_key(r[1][col]), reverse=not kd[1])
        pairs = []
        for i in range(len(rows)):
            target = r0 + i
            dr = target - rows[i][0]
            for c in range(c0, c1 + 1):
                pairs.append([key_of(c, target), shift_raw(rows[i][2][c - c0], 0, dr)])
        self.edit(pairs, "sort %s:%s" % (a, b))
        return [r[0] for r in rows]


def sort_key(v):
    if v is None:
        return [3, 0.0, ""]
    if isinstance(v, bool):
        return [2, 1.0 if v else 0.0, ""]
    if isinstance(v, str):
        return [1, 0.0, v.lower()]
    if is_err(v):
        return [4, 0.0, v.code]
    return [0, v, ""]


def map_refs(node, fn, rfn):
    k = node[0]
    if k == "ref":
        r = fn(node[1])
        if r is None:
            return ["err", "#REF!"]
        return ["ref", r]
    if k == "range":
        rr = rfn(node[1], node[2])
        if rr is None:
            return ["err", "#REF!"]
        return ["range", rr[0], rr[1]]
    if k == "bin":
        return ["bin", node[1], map_refs(node[2], fn, rfn), map_refs(node[3], fn, rfn)]
    if k == "neg" or k == "pct" or k == "paren":
        return [k, map_refs(node[1], fn, rfn)]
    if k == "call":
        return ["call", node[1], [map_refs(a, fn, rfn) for a in node[2]]]
    return node


def shift_raw(text, dc, dr):
    if text is None or not text.startswith("="):
        return text
    try:
        node = parse_formula(text[1:])
    except FormulaError:
        return text

    def fn(ref):
        c = ref[0]
        r = ref[1]
        if not ref[2]:
            c += dc
        if not ref[3]:
            r += dr
        if c < 0 or c >= 26 or r < 1 or r > MAXROW:
            return None
        return [c, r, ref[2], ref[3]]

    def rfn(p, q):
        a = fn(p)
        b = fn(q)
        if a is None or b is None:
            return None
        return [a, b]

    return "=" + unparse(map_refs(node, fn, rfn))


def rewrite_rows(text, at, delta):
    if text is None or not text.startswith("="):
        return text
    try:
        node = parse_formula(text[1:])
    except FormulaError:
        return text

    def fn(ref):
        r = ref[1]
        if delta > 0:
            if r >= at:
                r += 1
        else:
            if r == at:
                return None
            if r > at:
                r -= 1
        if r < 1 or r > MAXROW:
            return None
        return [ref[0], r, ref[2], ref[3]]

    def rfn(p, q):
        if delta > 0:
            return [fn(p), fn(q)]
        lo = p
        hi = q
        if lo[1] > hi[1]:
            lo = q
            hi = p
        if lo[1] == at and hi[1] == at:
            return None
        nlo = [lo[0], lo[1] - 1 if lo[1] > at else lo[1], lo[2], lo[3]]
        nhi = [hi[0], hi[1] - 1 if hi[1] >= at else hi[1], hi[2], hi[3]]
        return [nlo, nhi]

    return "=" + unparse(map_refs(node, fn, rfn))


# ---------------------------------------------------------------- CSV

def csv_field(s):
    if s == "" or ("," not in s and '"' not in s and "\n" not in s and s.strip() == s):
        return s
    return '"' + s.replace('"', '""') + '"'


def csv_write(rows):
    return "\n".join([",".join([csv_field(f) for f in row]) for row in rows]) + "\n"


def csv_read(text):
    rows = []
    row = []
    field = []
    i = 0
    n = len(text)
    quoted = False
    while i < n:
        c = text[i]
        if quoted:
            if c == '"':
                if i + 1 < n and text[i + 1] == '"':
                    field.append('"')
                    i += 1
                else:
                    quoted = False
            else:
                field.append(c)
        elif c == '"':
            quoted = True
        elif c == ",":
            row.append("".join(field))
            field = []
        elif c == "\n":
            row.append("".join(field))
            rows.append(row)
            row = []
            field = []
        else:
            field.append(c)
        i += 1
    if field or row:
        row.append("".join(field))
        rows.append(row)
    return rows


def sheet_rows(sh, raw):
    size = sh.used()
    rows = []
    for row in range(1, size[1] + 1):
        line = []
        for col in range(size[0] + 1):
            key = key_of(col, row)
            if raw:
                line.append(sh.raw.get(key, ""))
            else:
                line.append(fmt_general(sh.vals.get(key)))
        rows.append(line)
    return rows


def load(sh, rows, top):
    pairs = []
    for i in range(len(rows)):
        for j in range(len(rows[i])):
            if rows[i][j] != "":
                pairs.append([key_of(j, top + i), rows[i][j]])
    sh.edit(pairs, "load %d rows" % len(rows))


# ---------------------------------------------------------------- worksheets

class Lcg:
    def __init__(self, seed):
        self.state = seed & 0x7FFFFFFF

    def next(self):
        self.state = (self.state * 1103515245 + 12345) & 0x7FFFFFFF
        return self.state

    def below(self, n):
        return (self.next() >> 8) % n


def section(title):
    print("")
    print("#" * 8 + " " + title + " " + "#" * (60 - len(title)))


def demo_parser():
    section("tokenizer and parser")
    samples = ["1+2*3", "(1+2)*3", "-2^2", "2^3^2", "(2^3)^2", "A1+$B$2*c3", "SUM(A1:B3, 4, -C1)",
               "IF(A1>=10, \"big\", \"small\")", "\"say \"\"hi\"\"\" & B2", "1.5e3/2.5E-1", "50%*A2",
               "-(A1-B1)", "A1<>B1", "1-2-3", "1-(2-3)", "2*(3+4)*5", "--3", "MAX(1,2,3)-MIN(4,5)",
               "UPPER(CONCAT(\"a\",\"b\",1))", "A1:A3", "#REF!+1", "VLOOKUP(87, $E$2:$F$6, 2)",
               "1<2=TRUE", "3&4&5", "1/0", ".5+.25", "ROUND(2.675,2)", "-A1^2", "(-A1)^2"]
    for s in samples:
        toks = tokenize(s)
        node = parse_formula(s)
        back = unparse(strip_parens(node))
        again = strip_parens(parse_formula(back))
        ok = again == strip_parens(node)
        print("%-34s %2d toks  -> %-32s %s" % (s, len(toks), back, "ok" if ok else "MISMATCH"))
    print(" ".join([repr(t) for t in tokenize("SUM($A$1:B2)&\"x\"<=3.25")]))
    bad = ["1+", "(1", "SUM(1,", "\"open", "1..2", "A1:", "1 2", "@", ")"]
    for s in bad:
        try:
            parse_formula(s)
            print("%-10s parsed?!" % s)
        except FormulaError as e:
            print("%-10s error: %s" % (s, e))


def demo_budget():
    section("budget")
    sh = Sheet("Budget")
    rows = [["Category", "Jan", "Feb", "Mar", "Total", "Share", "Avg"],
            ["Rent", "1200", "1200", "1250"],
            ["Food", "412.35", "388.10", "455.7"],
            ["Transport", "95", "110.5", "87.25"],
            ["Utilities", "180.4", "175.99", "201.05"],
            ["Fun", "150", "75.5", "220"],
            ["Savings", "500", "500", "650"]]
    load(sh, rows, 1)
    pairs = []
    for r in range(2, 8):
        pairs.append(["E%d" % r, "=SUM(B%d:D%d)" % (r, r)])
        pairs.append(["F%d" % r, "=E%d/$E$9" % r])
        pairs.append(["G%d" % r, "=ROUND(AVG(B%d:D%d),2)" % (r, r)])
    pairs.append(["A9", "Total"])
    for c in "BCDE":
        pairs.append(["%s9" % c, "=SUM(%s2:%s8)" % (c, c)])
    pairs.append(["F9", "=SUM(F2:F7)"])
    sh.edit(pairs, "formulas")
    sh.formats = {"B": "f2", "C": "f2", "D": "f2", "E": ",2", "F": "%1", "G": "f2"}
    sh.render("loaded")
    sh.show_formulas(["E2", "F2", "G3", "E9", "F9"])
    res = sh.set("C3", "401.9")
    print("edit C3: recalculated %d cells: %s" % (len(res[0]), " ".join(res[0])))
    sh.insert_row(5)
    load(sh, [["Health", "60", "45.45", "130"]], 5)
    sh.copy_range("E4", "G4", "E5")
    sh.render("after inserting Health at row 5")
    sh.show_formulas(["E5", "F5", "G5", "B10", "E10", "F2", "F8"])
    sh.delete_row(3)
    sh.render("after deleting Food (row 3)")
    sh.show_formulas(["F2", "B9", "E9", "F9"])
    for i in range(3):
        print(sh.undo())
    sh.render("after 3 undos")
    print(sh.redo())
    print(sh.redo())
    sh.render("after 2 redos")
    print("CSV export:")
    text = csv_write(sheet_rows(sh, False))
    print(text, end="")
    back = csv_read(text)
    print("round trip rows equal:", back == sheet_rows(sh, False), len(back), "rows")
    tot = sh.get("E10")
    print("grand total repr:", repr(tot), "| %.6f" % tot, "| {:,.3f}".format(tot), "| %g" % tot)
    return sh


def demo_grades():
    section("grades")
    sh = Sheet("Grades")
    names = ["Ana", "Bruno", "Carla", "Duarte", "Eva", "Filipe", "Gil", "Helena", "Ines", "Joao", "Kika", "Luis"]
    rng = Lcg(2024)
    rows = [["Name", "T1", "T2", "T3", "Exam", "Avg", "Final", "Letter", "Pass", "Tag"]]
    for nm in names:
        row = [nm]
        for k in range(4):
            row.append(str(40 + rng.below(61)))
        rows.append(row)
    load(sh, rows, 1)
    table = [["0", "F"], ["50", "E"], ["60", "D"], ["70", "C"], ["80", "B"], ["90", "A"]]
    load(sh, [["Min", "Grade"]] + table, 1)
    sh.copy_range("K1", "K1", "K1")
    pairs = []
    for i in range(len(table) + 1):
        pairs.append(["L%d" % (i + 1), sh.raw.get("A%d" % (i + 1))])
        pairs.append(["M%d" % (i + 1), sh.raw.get("B%d" % (i + 1))])
    sh.edit(pairs, "move table")
    load(sh, rows[:8], 1)
    sh.edit([["L%d" % (i + 1), (["Min"] + [t[0] for t in table])[i]] for i in range(7)]
            + [["M%d" % (i + 1), (["Grade"] + [t[1] for t in table])[i]] for i in range(7)], "table")
    load(sh, rows[8:], 9)
    n = len(names)
    f = []
    f.append(["F2", "=AVG(B2:D2)"])
    f.append(["G2", "=ROUND(F2*0.6+E2*0.4,1)"])
    f.append(["H2", "=VLOOKUP(G2,$L$2:$M$7,2)"])
    f.append(["I2", "=IF(AND_OK(G2),1,0)"])
    f.append(["J2", "=CONCAT(UPPER(A2),\"-\",LEN(A2),IF(G2>=50,\"+\",\"-\"))"])
    sh.edit(f, "row 2 formulas")
    sh.set("I2", "=IF(G2>=50,\"yes\",\"no\")")
    sh.copy_range("F2", "J2", "F3")
    sh.copy_range("F3", "J3", "F4")
    sh.copy_range("F3", "J4", "F5")
    sh.copy_range("F2", "J5", "F6")
    sh.copy_range("F2", "J5", "F10")
    last = n + 1
    sh.edit([["A15", "Mean"], ["F15", "=AVG(F2:F%d)" % last], ["G15", "=AVG(G2:G%d)" % last],
             ["A16", "Best"], ["G16", "=MAX(G2:G%d)" % last], ["A17", "Worst"], ["G17", "=MIN(G2:G%d)" % last],
             ["A18", "Passed"], ["G18", "=COUNT(G2:G13)-COUNT_FAIL()"], ["H18", "=SUM(B2:E13)/COUNT(B2:E13)"]],
            "summary")
    sh.formats = {"F": "f2", "H": "", "G": "f1"}
    sh.render("computed")
    sh.show_formulas(["F7", "G9", "H13", "J11", "G18", "H18"])
    order = sh.sort_range("A2", "J13", [[7, True], [6, False], [0, True]])
    print("sort by letter asc, final desc, name asc; old rows:", order)
    sh.render("sorted")
    sh.show_formulas(["F2", "H2", "J5"])
    print(sh.undo())
    print("first row after undo:", sh.display("A2"), sh.display("G2"), sh.display("H2"))
    finals = [sh.get("G%d" % r) for r in range(2, last + 1)]
    print("finals:", finals)
    acc = 0.0
    for x in finals:
        acc += x
    print("sum finals %.6f  repr %r" % (acc, acc))
    return sh


def demo_loan():
    section("loan amortization")
    sh = Sheet("Loan")
    sh.edit([["A1", "Principal"], ["B1", "25000"], ["A2", "Rate/yr"], ["B2", "0.059"], ["A3", "Months"],
             ["B3", "24"], ["A4", "Payment"], ["B4", "=B1*(B2/12)/(1-(1+B2/12)^-B3)"],
             ["A6", "Month"], ["B6", "Interest"], ["C6", "Principal"], ["D6", "Balance"], ["E6", "Cum.Int"],
             ["A7", "0"], ["D7", "=B1"], ["E7", "0"],
             ["A8", "=A7+1"], ["B8", "=ROUND(D7*$B$2/12,2)"], ["C8", "=IF(A8=$B$3,D7,$B$4-B8)"],
             ["D8", "=D7-C8"], ["E8", "=E7+B8"]], "setup")
    sh.copy_range("A8", "E8", "A9")
    for r in range(10, 32):
        sh.copy_range("A%d" % (r - 1), "E%d" % (r - 1), "A%d" % r)
    sh.formats = {"B": ",2", "C": ",2", "D": ",2", "E": ",2"}
    sh.render("schedule")
    pay = sh.get("B4")
    print("payment repr %r  %%.2f %.2f  %%.6f %.6f" % (pay, pay, pay))
    for r in [8, 19, 30, 31]:
        print("row %d: interest %s principal %.6f balance %r" % (r, repr(sh.get("B%d" % r)), sh.get("C%d" % r),
                                                                 sh.get("D%d" % r)))
    print("total interest %.2f, last balance %.6f" % (sh.get("E31"), sh.get("D31")))
    res = sh.set("B2", "0.0725")
    print("rate change recalculated %d cells" % len(res[0]))
    print("new payment %.2f, total interest %.2f, last balance %.6f" % (sh.get("B4"), sh.get("E31"), sh.get("D31")))
    sh.set("B3", "36")
    print("36 months but only 24 rows: last balance %.2f" % sh.get("D31"))
    for r in [8, 20, 31]:
        print("  D%d %s" % (r, sh.raw.get("D%d" % r)))
    return sh


def demo_errors():
    section("errors and cycles")
    sh = Sheet("Errors")
    sh.edit([["A1", "10"], ["A2", "0"], ["A3", "abc"], ["A4", "'42"], ["A5", "TRUE"],
             ["B1", "=A1/A2"], ["B2", "=A3+1"], ["B3", "=NOPE(1)"], ["B4", "=A4*2"], ["B5", "=A5+A5"],
             ["B6", "=B1+1"], ["B7", "=IF(A2=0,\"zero\",A1/A2)"], ["B8", "=SUM(A1:A5)"], ["B9", "=COUNT(A1:A5)"],
             ["B10", "=A3&A4&A5"], ["B11", "=1+"], ["B12", "=foo+1"], ["B13", "=VLOOKUP(5,A1:A2,3)"],
             ["B14", "=(-8)^0.5"], ["B15", "=0^-1"], ["B16", "=10^400"], ["B17", "=MIN(A1:A3)"], ["B18", "=LEN(B1)"],
             ["C1", "=D1+1"], ["D1", "=E1+1"], ["E1", "=C1+1"], ["C2", "=C1*2"], ["C3", "=C3"],
             ["C4", "=A1*3"], ["C5", "=B10=\"abc42TRUE\""]], "errors")
    sh.render("with errors")
    sh.show_formulas(["B%d" % i for i in range(1, 19)] + ["C1", "C2", "C3", "C4", "C5"])
    res = sh.set("E1", "5")
    print("break cycle: order", res[0], "stuck", res[1])
    sh.show_formulas(["C1", "D1", "E1", "C2"])
    sh.set("C3", "=C4+1")
    sh.delete_row(1)
    sh.show_formulas(["A%d" % i for i in range(1, 5)] + ["B%d" % i for i in range(1, 6)] + ["C1", "C2", "C3"])
    sh.render("after deleting row 1")


def demo_formats():
    section("number formats")
    values = [0.0, 1.0, -1.0, 0.5, 1234.5678, -1234.5678, 1234567.891, 0.001234, 99.995, 1e-7, 123456789012.0,
              2.5, 3.5, -0.0049, 0.125, 1.0 / 3.0, 2.0 / 3.0, 1e21, 0.1 + 0.2, 1000000.0]
    for v in values:
        print("%-22r f2=%-16s ,2=%-18s %%1=%-14s g4=%-10s g12=%-16s gen=%-12s fmt=%s|%s" % (
            v, fmt_fixed(v, 2), fmt_thousands(v, 2), fmt_pct(v, 1), fmt_value(v, "g4"), fmt_value(v, "g12"),
            fmt_general(v), "{:,.2f}".format(v), "{:.1%}".format(v)))
    print("thousands match format(): %s" % all([fmt_thousands(v, 3) == "{:,.3f}".format(v) for v in values]))
    for v in [2.675, 0.125, 0.375, 1.005, 2.5, -2.5, 1234.5, 0.045]:
        print("round(%r,2)=%r round(%r)=%r %%.2f=%s %%.0f=%s" % (v, round(v, 2), v, round(v), "%.2f" % v,
                                                               "%.0f" % v))


def demo_fuzz(count):
    section("random sheets: full vs incremental recalculation")
    rng = Lcg(77)
    ops = ["+", "-", "*", "/", "^", "&", "<", "="]
    funcs = ["SUM", "MAX", "MIN", "AVG", "COUNT"]
    total_cycles = 0
    digest = 0
    for trial in range(count):
        sh = Sheet("Fuzz%d" % trial)
        keys = [key_of(c, r) for r in range(1, 6) for c in range(5)]
        for key in keys:
            roll = rng.below(10)
            if roll < 4:
                sh.raw[key] = str(rng.below(21) - 5)
            elif roll < 5:
                sh.raw[key] = "x" + str(rng.below(3))
            else:
                a = keys[rng.below(len(keys))]
                b = keys[rng.below(len(keys))]
                op = ops[rng.below(len(ops))]
                if rng.below(4) == 0:
                    fn = funcs[rng.below(len(funcs))]
                    sh.raw[key] = "=%s(%s:%s)%s%d" % (fn, a, b, op, rng.below(5) + 1)
                else:
                    sh.raw[key] = "=%s%s%s" % (a, op, b)
        res = sh.recalc_all()
        total_cycles += len(res[1])
        for step in range(6):
            key = keys[rng.below(len(keys))]
            if rng.below(2) == 0:
                sh.set(key, str(rng.below(9) + 1))
            else:
                other = keys[rng.below(len(keys))]
                sh.set(key, "=%s*2+1" % other)
        inc = [fmt_general(sh.get(k)) for k in keys]
        sh.recalc_all()
        full = [fmt_general(sh.get(k)) for k in keys]
        line = " ".join(full)
        for ch in line:
            digest = (digest * 31 + ord(ch)) & 0xFFFFFFFF
        if trial % 5 == 0 or inc != full:
            print("trial %3d %s %s" % (trial, "same" if inc == full else "DIFFERENT", line[:110]))
        if inc != full:
            for i in range(len(keys)):
                if inc[i] != full[i]:
                    print("   %s %s inc=%s full=%s" % (keys[i], sh.raw.get(keys[i]), inc[i], full[i]))
    print("cycles seen %d, digest %08x" % (total_cycles, digest))


def iter_cells(sh, a, b):
    for key in rect_keys(split_key(a), split_key(b)):
        v = sh.vals.get(key)
        if v is not None:
            yield [key, v]


def demo_report(b, g):
    section("report with f-strings and str.format")
    w = max([len(str(v)) for k, v in iter_cells(b, "A2", "A8")])
    for k, v in iter_cells(b, "A2", "A8"):
        row = k[1:]
        tot = b.get("E" + row)
        share = b.get("F" + row)
        print(f"{v:<{w}} | {tot:>{w + 2},.2f} | {share:>7.2%} | {share * 360:6.1f} deg | {'#' * int(share * 40)}")
    nums = [v for k, v in iter_cells(g, "G2", "G13")]
    lo = min(nums)
    hi = max(nums)
    buckets = {}
    for x in nums:
        bucket = int((x - lo) / (hi - lo) * 4.999)
        buckets[bucket] = buckets.get(bucket, 0) + 1
    for i in range(5):
        edge = lo + (hi - lo) * i / 5
        print("{:>6.2f} - {:<6.2f} {:<12} {}".format(edge, edge + (hi - lo) / 5, "*" * buckets.get(i, 0),
                                                      buckets.get(i, 0)))
    letters = [v for k, v in iter_cells(g, "H2", "H13")]
    counts = {}
    for x in letters:
        counts[x] = counts.get(x, 0) + 1
    print(", ".join(["%s:%d" % (k, counts[k]) for k in sorted(counts, key=lambda c: [-counts[c], c])]))
    mean = 0.0
    for x in nums:
        mean += x
    mean /= len(nums)
    var = 0.0
    for x in nums:
        var += (x - mean) ** 2
    var /= len(nums) - 1
    print(f"n={len(nums)} mean={mean:.4f} var={var:.6f} sd={var ** 0.5:.6f} repr={mean!r} cv={var ** 0.5 / mean:.3%}")


def main():
    count = 60
    arg = os.getenv("SHEET_TRIALS")
    if arg:
        count = int(arg)
    demo_parser()
    b = demo_budget()
    g = demo_grades()
    demo_loan()
    demo_errors()
    demo_formats()
    demo_report(b, g)
    demo_fuzz(count)
    section("csv quoting")
    rows = [["plain", "with,comma", 'with "quote"', " padded ", "multi\nline", ""],
            ["=A1", "'x", "a,\"b\",c", '""', ",", "end"]]
    text = csv_write(rows)
    print(text, end="")
    print(csv_read(text) == rows, csv_read(text))
    print("raw budget csv:")
    print(csv_write(sheet_rows(b, True)), end="")
    print("evals: budget %d grades %d" % (b.evals, g.evals))


main()
