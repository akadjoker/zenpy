#!/usr/bin/env python3
"""Random valid Python programs for zenpy, from a seed (Csmith style).

usage: gen.py SEED [--kind mix|rand|game]  > prog.py
       gen.py --features                   one line per feature, with its snippet

Every program prints checksums as it goes, so a wrong value shows up near where it happens. Only the features switched
on in FEATURES are generated; a task that adds a feature to zenpy turns its line on. Tuples are never printed (zenpy
prints them as lists), floats are never summed with sum() and integers stay far from 64 bits.
"""
import random
import re
import sys

# name: (on, snippet that prints something). The snippets are what `run.py --probe` checks against CPython.
FEATURES = {
    "int_math":        (True, "print([7 // -2, -7 // 2, 7 % -3, -7 % 3, 2 ** 10, 5 & 3, 5 | 3, 5 ^ 3, ~5, 1 << 4, -16 >> 2])"),
    "float_math":      (True, "print(1.5 + 2.25, 7 / 2, 1e3 % 7.5, -1.5 // 1.0, abs(-2.5), round(2.675, 2))"),
    "chained_compare": (True, "x = 3\nprint(1 < x < 5, 1 < x > 5, x == 3 != 4)"),
    "bool_ops":        (True, "print(0 or 'a', 1 and 'b', None or [], not 0, 1 if [] else 2)"),
    "str_methods":     (True, "s = ' Hello, World '\nprint(s.strip().upper(), s.lower(), s.replace('l', 'L'), s.find('o'), s.count('l'), s.split(','), '-'.join(['a', 'b']), s.strip().startswith('He'), 'ab' * 3, s[2:5], s[::-1], s[-3:])"),
    "str_format":      (True, "x = 3.14159\nn = 7\nprint(f'{x:.2f} {n:04d} {n:>5} {n:<5}|', '%d-%s' % (n, 'a'), '{}-{}'.format(n, x), repr('a'), str(n))"),
    "list_methods":    (True, "xs = [3, 1, 2]\nxs.append(5)\nxs.insert(1, 9)\nxs.extend([7, 7])\nxs.sort()\nprint(xs, xs.index(7), xs.count(7), xs.pop(), xs.pop(0), xs[1:3], xs[::-1])\nxs.reverse()\nprint(xs)"),
    "list_remove":     (True, "xs = [5, 0, 1, 0]\nxs.remove(0)\nprint(xs)"),
    "list_slicing":    (True, "xs = list(range(10))\nprint(xs[-3:], xs[:-7], xs[1::3], xs[100:])"),
    "slice_assign":    (False, "xs = list(range(10))\nxs[2:4] = [0]\nprint(xs)"),
    "kwonly_args":     (False, "def f(a, *args, c=3):\n    return [a, list(args), c]\nprint(f(1, 2, c=4))"),
    "dict_methods":    (True, "d = {'a': 1}\nd['b'] = 2\nd.update({'c': 3})\nprint(d, d.get('z', 0), d.pop('a'), d.setdefault('q', 5), sorted(d.keys()), sorted(d.values()), 'b' in d, len(d))"),
    "sets":            (True, "s = {1, 2, 3}\ns.add(4)\ns.discard(9)\nprint(sorted(s | {7}), sorted(s & {1, 2, 9}), sorted(s - {1}), 2 in s, len(s))"),
    "comprehensions":  (True, "print([x * x for x in range(6) if x % 2], {k: k + 1 for k in range(3)}, sorted({x % 3 for x in range(9)}))"),
    "sorted_key":      (True, "print(sorted([3, 1, 2], key=lambda x: -x), sorted(['bb', 'a', 'ccc'], key=len, reverse=True), sorted([[2, 'b'], [1, 'z'], [2, 'a']]))"),
    "enumerate_zip":   (True, "print([[i, x] for i, x in enumerate('abc')], [[a, b] for a, b in zip([1, 2, 3], 'xy')])"),
    "tuple_unpack":    (True, "a, b = 1, 2\na, b = b, a\nx, *rest = [1, 2, 3]\nprint(a, b, x, rest)"),
    "loops":           (True, "t = 0\nfor i in range(10):\n    if i == 7:\n        break\n    if i % 2:\n        continue\n    t += i\nj = 0\nwhile j < 5:\n    j += 1\nprint(t, j)"),
    "for_else":        (False, "for i in range(3):\n    pass\nelse:\n    print('else')"),
    "try_except":      (True, "try:\n    1 // 0\nexcept ZeroDivisionError as e:\n    print(type(e).__name__)\nfinally:\n    print('f')"),
    "custom_exception": (True, "class E(Exception):\n    pass\ntry:\n    raise E('m')\nexcept E as e:\n    print(e.args[0], isinstance(e, Exception))"),
    "lookup_errors":   (True, "d = {}\nxs = [1]\nfor f in (lambda: d['k'], lambda: xs[5], lambda: int('x'), lambda: None.x):\n    try:\n        f()\n    except Exception as e:\n        print(type(e).__name__)"),
    "defaults_kwargs": (True, "def f(a, b=2, *args, **kw):\n    return [a, b, list(args), sorted(kw.items())]\nprint(f(1), f(1, 5, 6, 7, z=9), f(b=1, a=0))"),
    "closures":        (True, "def mk():\n    n = 0\n    def inc():\n        nonlocal n\n        n += 1\n        return n\n    return inc\nc = mk()\nc()\nprint(c(), (lambda x, k=3: x * k)(4))"),
    "generators":      (True, "def g(n):\n    for i in range(n):\n        yield i * i\nprint(list(g(4)), sum(g(5)))"),
    "recursion":       (True, "def fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)\nprint(fib(15))"),
    "classes":         (True, "class A:\n    k = 0\n    def __init__(self, v):\n        self.v = v\n        A.k += 1\n    def get(self):\n        return self.v\nclass B(A):\n    def __init__(self, v, w):\n        super().__init__(v)\n        self.w = w\n    def get(self):\n        return super().get() + self.w\nb = B(1, 2)\nprint(b.get(), A.k, isinstance(b, A))"),
    "dunders":         (True, "class P:\n    def __init__(self, x):\n        self.x = x\n    def __str__(self):\n        return 'P' + str(self.x)\n    def __eq__(self, o):\n        return self.x == o.x\n    def __lt__(self, o):\n        return self.x < o.x\n    def __add__(self, o):\n        return P(self.x + o.x)\n    def __len__(self):\n        return self.x\nprint(str(P(1) + P(2)), P(1) == P(1), sorted([P(3), P(1)])[0].x, len(P(4)), P(2) in [P(2)])"),
    "staticmethod":    (False, "class S:\n    @staticmethod\n    def f():\n        return 1\nprint(S.f())"),
    "properties":      (False, "class S:\n    @property\n    def f(self):\n        return 1\nprint(S().f)"),
    "global_stmt":     (True, "g = 0\ndef f():\n    global g\n    g += 1\nf()\nprint(g)"),
    "math_module":     (True, "import math\nprint(math.sqrt(16), math.floor(2.7), math.ceil(2.1), math.hypot(3, 4), math.pi > 3, round(math.sin(1.0), 6))"),
    "walrus":          (False, "if (n := 5) > 3:\n    print(n)"),
    "match":           (False, "print(1)"),
    "tuple_print":     (False, "print((1, 2))"),
    "float_sum":       (False, "print(sum([0.1] * 10))"),
}

WORDS = ["alpha", "beta", "gamma", "delta", "x", "yy", "zeta_1", "ab cd", "Hello", "WORLD", "a,b", "one two", "k-v", ""]
KEYS = ["a", "b", "c", "dd", "key", "z1"]
CLASS_NAMES = ["Cell", "Item", "Node", "Unit", "Box", "Token", "Vec", "Slot", "Mark", "Rule"]
FIELD_NAMES = ["x", "y", "n", "count", "hp", "score", "name", "tag", "items", "vals", "pos", "kind"]
EXC_KINDS = ["ZeroDivisionError", "IndexError", "KeyError", "ValueError", "TypeError", "AttributeError"]

PROLOGUE = '''chk = 0

def mix(v):
    global chk
    chk = (chk * 31 + v) % 1000003

def H(x):
    if x is None:
        return 7
    if x is True or x is False:
        return 1 if x else 0
    if isinstance(x, int):
        return x % 1000003
    if isinstance(x, float):
        return int(x * 1000) % 1000003
    if isinstance(x, str):
        t = 0
        for i in range(len(x)):
            t = (t * 33 + ord(x[i]) + i) % 1000003
        return t
    if isinstance(x, (list, tuple)):
        t = 11
        for e in x:
            t = (t * 31 + H(e)) % 1000003
        return t
    if isinstance(x, dict):
        t = 13
        for k in sorted(x.keys()):
            t = (t * 31 + H(k) * 7 + H(x[k])) % 1000003
        return t
    return 3

def P(tag, v):
    h = H(v)
    mix(h)
    print(tag, h)
'''


class Sym:
    def __init__(self):
        self.vars = []  # (name, type)

    def add(self, name, t):
        self.vars.append((name, t))

    def of(self, t):
        return [n for n, k in self.vars if k == t]


class Cls:
    def __init__(self, name, parent):
        self.name = name
        self.parent = parent
        self.fields = []   # (name, type)
        self.methods = []  # (name, [param types], ret type)
        self.dunders = set()


class Gen:
    def __init__(self, seed, kind):
        self.r = random.Random(seed)
        self.seed = seed
        self.kind = kind
        self.out = []
        self.ind = 0
        self.n = 0
        self.funcs = []     # (name, [param types], ret type, n_defaults)
        self.classes = []
        self.scopes = [Sym()]
        self.loop_depth = 0
        self.in_func = False

    def on(self, f):
        return FEATURES[f][0]

    def emit(self, line):
        self.out.append("    " * self.ind + line)

    def fresh(self, p="v"):
        self.n += 1
        return "%s%d" % (p, self.n)

    def sym(self):
        return self.scopes[-1]

    def visible(self, t):
        names = []
        for s in self.scopes:
            names += s.of(t)
        return names

    def pick(self, xs):
        return xs[self.r.randrange(len(xs))]

    def chance(self, p):
        return self.r.random() < p

    # ---- expressions -------------------------------------------------
    def lit(self, t):
        r = self.r
        if t == "int":
            return str(r.randint(-20, 120))
        if t == "float":
            return self.pick(["0.5", "1.5", "2.25", "-3.75", "10.0", "0.1", "100.5", "7.125", "-0.5"])
        if t == "str":
            return repr(self.pick(WORDS))
        if t == "bool":
            return self.pick(["True", "False"])
        if t == "ilist":
            return "[" + ", ".join(str(r.randint(-9, 60)) for _ in range(r.randint(1, 6))) + "]"
        if t == "sdict":
            ks = r.sample(KEYS, r.randint(1, 4))
            return "{" + ", ".join("%r: %d" % (k, r.randint(-5, 50)) for k in ks) + "}"
        if t == "iset":
            return "{" + ", ".join(str(r.randint(0, 20)) for _ in range(r.randint(1, 5))) + "}"
        raise ValueError(t)

    def nz(self):
        return self.pick(["2", "3", "-3", "7", "-1", "5", "10", "-4", "13"])

    def obj_of(self, field_type):
        out = []
        for s in self.scopes:
            for n, k in s.vars:
                if k.startswith("obj:"):
                    c = self.cls(k[4:])
                    for fn, ft in self.all_fields(c):
                        if ft == field_type:
                            out.append("%s.%s" % (n, fn))
        return out

    def cls(self, name):
        for c in self.classes:
            if c.name == name:
                return c
        raise KeyError(name)

    def all_fields(self, c):
        fs = []
        while c is not None:
            fs = c.fields + fs
            c = self.cls(c.parent) if c.parent else None
        return fs

    def all_methods(self, c):
        ms = []
        seen = set()
        while c is not None:
            for m in c.methods:
                if m[0] not in seen:
                    seen.add(m[0])
                    ms.append(m)
            c = self.cls(c.parent) if c.parent else None
        return ms

    def call_expr(self, t, d):
        cands = [f for f in self.funcs if f[2] == t]
        if not cands:
            return None
        name, ptypes, ret, ndef = self.pick(cands)
        nargs = len(ptypes) - (self.r.randint(0, ndef) if ndef else 0)
        args = [self.expr(pt, d - 1) for pt in ptypes[:nargs]]
        return "%s(%s)" % (name, ", ".join(args))

    def method_expr(self, t, d):
        objs = []
        for s in self.scopes:
            for n, k in s.vars:
                if k.startswith("obj:"):
                    for m in self.all_methods(self.cls(k[4:])):
                        if m[2] == t:
                            objs.append((n, m))
        if not objs:
            return None
        n, (mn, pts, rt) = self.pick(objs)
        return "%s.%s(%s)" % (n, mn, ", ".join(self.expr(p, d - 1) for p in pts))

    def expr(self, t, d=3):
        r = self.r
        if d <= 0 or self.chance(0.18):
            vs = self.visible(t)
            if vs and self.chance(0.7):
                return "list(%s)" % self.pick(vs) if t == "ilist" else self.pick(vs)
            if t in ("int", "float", "str", "ilist"):
                fs = self.obj_of(t)
                if fs and self.chance(0.5):
                    return "list(%s)" % self.pick(fs) if t == "ilist" else self.pick(fs)
            return self.lit(t)
        fn = getattr(self, "e_" + t)
        s = fn(d)
        return s if s is not None else self.lit(t)

    def e_int(self, d):
        r = self.r
        k = r.randrange(24)
        a = lambda: self.expr("int", d - 1)
        if k == 0: return "(%s + %s)" % (a(), a())
        if k == 1: return "(%s - %s)" % (a(), a())
        if k == 2: return "((%s %% 10007) * (%s %% 10007))" % (a(), a())
        if k == 3: return "(%s // %s)" % (a(), self.nz())
        if k == 4: return "(%s %% %s)" % (a(), self.nz())
        if k == 5: return "abs(%s)" % a()
        if k == 6: return "min(%s, %s)" % (a(), a())
        if k == 7: return "max(%s, %s)" % (a(), a())
        if k == 8:
            xs = self.expr("ilist", d - 1)
            return "len(%s)" % xs
        if k == 9:
            xs = self.expr("ilist", d - 1)
            return "(%s[%s %% len(%s)] if %s else 0)" % (xs, a(), xs, xs) if self.is_name(xs) else "len(%s)" % xs
        if k == 10: return "(%s if %s else %s)" % (a(), self.expr("bool", d - 1), a())
        if k == 11: return "int(%s %% 1000.0)" % self.expr("float", d - 1)
        if k == 12: return "((%s & 1023) << (%s & 7))" % (a(), a())
        if k == 13: return "(%s >> (%s & 7))" % (a(), a())
        if k == 14: return "(%s %s %s)" % (a(), self.pick(["&", "|", "^"]), a())
        if k == 15: return "len(%s)" % self.expr("str", d - 1)
        if k == 16:
            c = self.call_expr("int", d)
            return c if c else "(~%s)" % a()
        if k == 17:
            c = self.method_expr("int", d)
            return c if c else "(-%s)" % a()
        if k == 18: return "(%s %% 7) ** %d" % (a(), r.randint(0, 3))
        if k == 19: return "%s.find(%s)" % (self.expr("str", d - 1), self.expr("str", 0))
        if k == 20: return "%s.get(%r, %s)" % (self.expr("sdict", d - 1), self.pick(KEYS), a())
        if k == 21: return "len(%s)" % self.expr("iset", d - 1)
        if k == 22: return "sum(%s)" % self.expr("ilist", d - 1)
        return "(%s %% 100003)" % a()

    def is_name(self, s):
        return s.replace("_", "").replace(".", "").isalnum() and not s[0].isdigit()

    def e_float(self, d):
        r = self.r
        k = r.randrange(12)
        a = lambda: self.expr("float", d - 1)
        if k == 0: return "(%s + %s)" % (a(), a())
        if k == 1: return "(%s - %s)" % (a(), a())
        if k == 2: return "((%s %% 100.0) * (%s %% 100.0))" % (a(), a())
        if k == 3: return "(%s / (abs(%s) + 1.0))" % (a(), a())
        if k == 4: return "(%s / %s)" % (self.expr("int", d - 1), self.nz())
        if k == 5: return "float(%s)" % self.expr("int", d - 1)
        if k == 6: return "abs(%s)" % a()
        if k == 7: return "round(%s %% 1000.0, %d)" % (a(), r.randint(0, 3))
        if k == 8 and self.on("math_module"): return "math.sqrt(abs(%s) %% 10000.0)" % a()
        if k == 9 and self.on("math_module"): return "math.sin(%s %% 100.0)" % a()
        if k == 10: return "min(%s, %s)" % (a(), a())
        return "(%s %% 1000.0)" % a()

    def e_str(self, d):
        r = self.r
        k = r.randrange(16)
        a = lambda: self.expr("str", d - 1)
        if k == 0: return "(%s + %s)" % (a(), a())
        if k == 1: return "(%s * %d)" % (a(), r.randint(0, 3))
        if k == 2: return "%s[%s:%s]" % (self.wrap(a()), self.small_idx(), self.small_idx())
        if k == 3: return "%s.upper()" % self.wrap(a())
        if k == 4: return "%s.lower()" % self.wrap(a())
        if k == 5: return "%s.strip()" % self.wrap(a())
        if k == 6: return "%s.replace(%r, %r)" % (self.wrap(a()), self.pick(["a", "l", " ", "e"]), self.pick(["", "XY", "-"]))
        if k == 7: return "str(%s)" % self.expr("int", d - 1)
        if k == 8:
            x, y = self.expr("int", d - 1), self.expr("int", d - 1)
            return "(str(%s) + ':' + str(%s))" % (x, y) if '"' in x + y else "f\"{(%s)}:{(%s)}\"" % (x, y)
        if k == 9: return "%s.join(%s)" % (self.wrap(self.lit("str")), "[%s, %s]" % (a(), a()))
        if k == 10:
            x = self.expr("int", d - 1)
            return "format(%s, '>6')" % x if '"' in x else "f\"{(%s):>6}\"" % x
        if k == 11:
            x = self.expr("float", d - 1)
            return "format(%s, '.2f')" % x if '"' in x else "f\"{(%s):.2f}\"" % x
        if k == 12: return "%s.title()" % self.wrap(a())
        if k == 13: return "%s[::-1]" % self.wrap(a())
        if k == 14: return "(%s if %s else %s)" % (a(), self.expr("bool", d - 1), a())
        return "repr(%s)" % a()

    def wrap(self, s):
        return s if self.is_name(s) or (s.startswith("(") and s.endswith(")")) or (s[0] in "'\"" and s[-1] == s[0] and s.count(s[0]) == 2) else "(%s)" % s

    def small_idx(self):
        return self.pick(["", "0", "1", "2", "-1", "-2", "3", "100"])

    def e_bool(self, d):
        r = self.r
        k = r.randrange(12)
        if k == 0: return "(%s %s %s)" % (self.expr("int", d - 1), self.pick(["<", "<=", ">", ">=", "==", "!="]), self.expr("int", d - 1))
        if k == 1: return "(%s %s %s)" % (self.expr("float", d - 1), self.pick(["<", ">", "<=", ">="]), self.expr("float", d - 1))
        if k == 2: return "(%s %s %s)" % (self.expr("str", d - 1), self.pick(["==", "!=", "<", ">"]), self.expr("str", d - 1))
        if k == 3: return "(%s in %s)" % (self.expr("int", d - 1), self.expr("ilist", d - 1))
        if k == 4: return "(%s and %s)" % (self.expr("bool", d - 1), self.expr("bool", d - 1))
        if k == 5: return "(%s or %s)" % (self.expr("bool", d - 1), self.expr("bool", d - 1))
        if k == 6: return "(not %s)" % self.expr("bool", d - 1)
        if k == 7 and self.on("chained_compare"):
            return "(%s < %s < %s)" % (self.expr("int", d - 1), self.expr("int", d - 1), self.expr("int", d - 1))
        if k == 8: return "%s.startswith(%s)" % (self.wrap(self.expr("str", d - 1)), self.expr("str", 0))
        if k == 9: return "(%r in %s)" % (self.pick(KEYS), self.expr("sdict", d - 1))
        if k == 10: return "(%s in %s)" % (self.expr("int", d - 1), self.expr("iset", d - 1))
        return "(%s %% 2 == 0)" % self.expr("int", d - 1)

    def e_ilist(self, d):
        r = self.r
        k = r.randrange(14)
        a = lambda: self.expr("ilist", d - 1)
        if k == 0: return "(%s + %s)" % (a(), a())
        if k == 1: return "sorted(%s)" % a()
        if k == 2: return "%s[%s:%s]" % (self.wrap(a()), self.small_idx(), self.small_idx())
        if k == 3: return "[%s for x in %s if %s]" % (self.sub(), a(), self.sub("x", "bool"))
        if k == 4: return "list(range(%d, %d, %d))" % (r.randint(-5, 5), r.randint(0, 20), self.pick([1, 2, 3]))
        if k == 5: return "[%s for x in range(%d)]" % (self.sub(), r.randint(0, 8))
        if k == 6: return "sorted(%s, key=lambda x: (x %% 3, -x))" % a()
        if k == 7: return "sorted(%s, reverse=True)" % a()
        if k == 8: return "list(reversed(%s))" % a()
        if k == 9: return "list(%s.values())" % self.expr("sdict", d - 1)
        if k == 10: return "sorted(%s)" % self.expr("iset", d - 1)
        if k == 11:
            c = self.call_expr("ilist", d)
            return c if c else a()
        if k == 12: return "list(map(len, %s.split()))" % self.wrap(self.expr("str", d - 1))
        return "(%s * %d)" % (a(), r.randint(0, 2))

    def sub(self, v="x", t="int"):
        r = self.r
        if t == "bool":
            return self.pick(["%s %% 2 == 0" % v, "%s > 10" % v, "%s != 3" % v, "%s %% 3 != 1" % v])
        return self.pick([v, "%s * 2" % v, "%s + %d" % (v, r.randint(1, 9)), "%s %% 7" % v, "-%s" % v, "%s // 2" % v, "abs(%s - 5)" % v])

    def e_sdict(self, d):
        r = self.r
        k = r.randrange(5)
        if k == 0: return "{k: %s for k in %r}" % (self.sub("len(k)"), r.sample(KEYS, r.randint(1, 4)))
        if k == 1: return "dict(zip(%r, %s))" % (r.sample(KEYS, 3), self.expr("ilist", d - 1))
        if k == 2:
            c = self.call_expr("sdict", d)
            return c if c else self.lit("sdict")
        if k == 3: return "dict(%s)" % self.expr("sdict", d - 1)
        return "{**%s, %r: %s}" % (self.expr("sdict", d - 1), self.pick(KEYS), self.expr("int", d - 1)) if False else self.lit("sdict")

    def e_iset(self, d):
        k = self.r.randrange(5)
        if k == 0: return "set(%s)" % self.expr("ilist", d - 1)
        if k == 1: return "(%s | %s)" % (self.expr("iset", d - 1), self.expr("iset", d - 1))
        if k == 2: return "(%s & %s)" % (self.expr("iset", d - 1), self.expr("iset", d - 1))
        if k == 3: return "(%s - %s)" % (self.expr("iset", d - 1), self.expr("iset", d - 1))
        return "{x %% 5 for x in %s}" % self.expr("ilist", d - 1)

    # ---- statements --------------------------------------------------
    def new_var(self, t, d=3):
        name = self.fresh()
        self.emit("%s = %s" % (name, self.expr(t, d)))
        self.sym().add(name, t)
        return name

    def check(self, name=None):
        sym = [(n, t) for s in self.scopes for n, t in s.vars if not t.startswith("obj:")]
        if not sym:
            return
        n, t = self.pick(sym)
        tag = "L%d" % len(self.out)
        if t in ("sdict",) and self.chance(0.5):
            self.emit("print(%r, %s)" % (tag, n))
        elif t == "iset":
            self.emit("print(%r, sorted(%s))" % (tag, n))
        elif t in ("int", "str", "bool", "ilist") and self.chance(0.5):
            self.emit("print(%r, %s)" % (tag, n))
        elif t == "float" and self.chance(0.5):
            self.emit("print(%r, round(%s, 4))" % (tag, n))
        self.emit("P(%r, %s)" % (tag + "h", n if t != "iset" else "sorted(%s)" % n))

    def stmt(self, d):
        r = self.r
        weights = [("assign", 6), ("aug", 4), ("if", 4 if d > 0 else 0), ("for", 4 if d > 0 else 0), ("while", 2 if d > 0 else 0),
                   ("list", 5), ("dict", 4), ("set", 2), ("try", 3 if d > 0 else 0), ("obj", 3 if self.classes else 0),
                   ("str", 2), ("check", 3), ("loopctl", 2 if self.loop_depth else 0), ("global", 0)]
        total = sum(w for _, w in weights)
        x = r.uniform(0, total)
        for name, w in weights:
            x -= w
            if x <= 0 and w > 0:
                return getattr(self, "s_" + name)(d)
        return self.s_assign(d)

    def block(self, d, lo=1, hi=4):
        self.ind += 1
        mark = len(self.sym().vars)
        before = len(self.out)
        for _ in range(self.r.randint(lo, hi)):
            self.stmt(d - 1)
        if len(self.out) == before:
            self.emit("pass")
        del self.sym().vars[mark:]
        self.ind -= 1

    def s_assign(self, d):
        t = self.pick(["int", "int", "float", "str", "bool", "ilist", "sdict", "iset", "int", "str"])
        vs = self.visible(t)
        if vs and self.chance(0.4):
            v = self.pick(vs)
            if v not in self.readonly:
                cap = {"str": "[-60:]", "ilist": "[-30:]"}.get(t, "")
                self.emit("%s = (%s)%s" % (v, self.expr(t, 3), cap) if cap else "%s = %s" % (v, self.expr(t, 3)))
                return
        self.new_var(t)

    readonly = set()

    def s_aug(self, d):
        t = self.pick(["int", "int", "float", "str"])
        vs = [v for v in self.visible(t) if v not in self.readonly]
        if not vs:
            return self.s_assign(d)
        v = self.pick(vs)
        if t == "int":
            op = self.pick(["+=", "-=", "*=", "//=", "%=", "&=", "|=", "^="])
            if op == "*=":
                self.emit("%s = (%s %% 10007) * %s" % (v, v, self.pick(["2", "3", "-1", "5"])))
            elif op in ("//=", "%="):
                self.emit("%s %s %s" % (v, op, self.nz()))
            else:
                self.emit("%s %s %s" % (v, op, self.expr("int", 2)))
        elif t == "float":
            self.emit("%s %s %s" % (v, self.pick(["+=", "-="]), self.expr("float", 2)))
            self.emit("%s = %s %% 100000.0" % (v, v))
        else:
            self.emit("%s += %s" % (v, self.expr("str", 2)))
            self.emit("%s = %s[-40:]" % (v, v))

    def s_if(self, d):
        self.emit("if %s:" % self.expr("bool", 2))
        self.block(d)
        while self.chance(0.3):
            self.emit("elif %s:" % self.expr("bool", 2))
            self.block(d)
        if self.chance(0.5):
            self.emit("else:")
            self.block(d)

    def s_for(self, d):
        r = self.r
        k = r.randrange(6)
        v = self.fresh("i")
        mark = len(self.sym().vars)
        head = len(self.out)
        if k == 0:
            self.emit("for %s in range(%d):" % (v, r.randint(0, 9)))
            self.sym().add(v, "int")
        elif k == 1:
            xs = self.expr("ilist", 2)
            self.emit("for %s in %s:" % (v, xs))
            self.sym().add(v, "int")
        elif k == 2:
            w = self.fresh("w")
            xs = self.expr("ilist", 2)
            self.emit("for %s, %s in enumerate(%s):" % (v, w, xs))
            self.sym().add(v, "int")
            self.sym().add(w, "int")
        elif k == 3:
            w = self.fresh("w")
            dd = self.expr("sdict", 2)
            self.emit("for %s, %s in sorted(%s.items()):" % (v, w, dd))
            self.sym().add(v, "str")
            self.sym().add(w, "int")
        elif k == 4:
            w = self.fresh("w")
            self.emit("for %s, %s in zip(%s, %s):" % (v, w, self.expr("ilist", 2), self.expr("ilist", 2)))
            self.sym().add(v, "int")
            self.sym().add(w, "int")
        else:
            self.emit("for %s in %s:" % (v, self.wrap(self.expr("str", 2))))
            self.sym().add(v, "str")
        self.loop_depth += 1
        saved = set(self.readonly)
        for n, _ in self.sym().vars[mark:]:
            self.readonly.add(n)
        self.readonly |= set(re.findall(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", self.out[head]))
        self.block(d)
        self.readonly = saved
        self.loop_depth -= 1
        del self.sym().vars[mark:]

    def s_while(self, d):
        c = self.fresh("c")
        self.emit("%s = 0" % c)
        self.sym().add(c, "int")
        self.readonly.add(c)
        self.emit("while %s < %d:" % (c, self.r.randint(1, 6)))
        self.ind += 1
        self.emit("%s += 1" % c)
        self.ind -= 1
        self.loop_depth += 1
        self.block(d)
        self.loop_depth -= 1

    def s_loopctl(self, d):
        self.emit("if %s:" % self.expr("bool", 2))
        self.ind += 1
        self.emit(self.pick(["break", "continue"]))
        self.ind -= 1

    def s_list(self, d):
        vs = [v for v in self.visible("ilist") if v not in self.readonly]
        if not vs:
            return self.new_var("ilist")
        v = self.pick(vs)
        k = self.r.randrange(13)
        e = lambda: self.expr("int", 2)
        if k == 0: self.emit("%s.append(%s)" % (v, e()))
        elif k == 1: self.emit("%s.extend(%s)" % (v, self.expr("ilist", 2)))
        elif k == 2: self.emit("%s.insert(%s, %s)" % (v, self.pick(["0", "1", "-1", "100"]), e()))
        elif k == 3:
            self.emit("if %s:" % v); self.ind += 1; self.emit("%s.pop(%s)" % (v, self.pick(["", "0", "-1"]))); self.ind -= 1
        elif k == 4: self.emit("%s.sort()" % v)
        elif k == 5: self.emit("%s.reverse()" % v)
        elif k == 6:
            x = self.fresh("rm")
            self.emit("%s = %s" % (x, e()))
            self.emit("if %s in %s:" % (x, v)); self.ind += 1; self.emit("%s.remove(%s)" % (v, x)); self.ind -= 1
        elif k == 7:
            ix = self.fresh("ix")
            self.emit("if %s:" % v); self.ind += 1
            self.emit("%s = %s %% len(%s)" % (ix, e(), v)); self.emit("%s[%s] = %s" % (v, ix, e())); self.ind -= 1
        elif k == 8:
            self.emit("if %s:" % v); self.ind += 1; self.emit("del %s[%s %% len(%s)]" % (v, e(), v)); self.ind -= 1
        elif k == 9: self.emit("%s += [%s]" % (v, e()))
        elif k == 10: self.emit("%s = %s[-30:]" % (v, v))
        elif k == 11: self.emit("%s.sort(key=lambda x: (x %% 4, x))" % v)
        elif self.on("slice_assign"): self.emit("%s[%s:%s] = %s" % (v, self.small_idx(), self.small_idx(), self.expr("ilist", 1)))
        else: self.emit("%s.sort()" % v)
        if k in (0, 1, 2, 9):
            self.emit("%s = %s[-30:]" % (v, v))

    def s_dict(self, d):
        vs = [v for v in self.visible("sdict") if v not in self.readonly]
        if not vs:
            return self.new_var("sdict")
        v = self.pick(vs)
        k = self.r.randrange(8)
        key = repr(self.pick(KEYS))
        if k == 0: self.emit("%s[%s] = %s" % (v, key, self.expr("int", 2)))
        elif k == 1: self.emit("%s.update(%s)" % (v, self.expr("sdict", 2)))
        elif k == 2: self.emit("%s.pop(%s, %s)" % (v, key, self.expr("int", 1)))
        elif k == 3:
            self.emit("%s.setdefault(%s, 0)" % (v, key))
            self.emit("%s[%s] += %s" % (v, key, self.expr("int", 1)))
        elif k == 4:
            self.emit("if %s in %s:" % (key, v)); self.ind += 1; self.emit("del %s[%s]" % (v, key)); self.ind -= 1
        elif k == 5:
            self.emit("for kk in list(%s.keys()):" % v); self.ind += 1; self.emit("%s[kk] = %s[kk] %% 1000 + 1" % (v, v)); self.ind -= 1
        elif k == 6: self.emit("%s = {a: b for a, b in %s.items() if %s}" % (v, v, self.pick(["b > 0", "b % 2 == 0", "len(a) > 1", "True"])))
        else: self.emit("%s[%s] = %s.get(%s, 0) + 1" % (v, key, v, key))

    def s_set(self, d):
        vs = [v for v in self.visible("iset") if v not in self.readonly]
        if not vs:
            return self.new_var("iset")
        v = self.pick(vs)
        k = self.r.randrange(5)
        if k == 0: self.emit("%s.add(%s %% 30)" % (v, self.expr("int", 2)))
        elif k == 1: self.emit("%s.discard(%s %% 30)" % (v, self.expr("int", 2)))
        elif k == 2: self.emit("%s = %s | %s" % (v, v, self.expr("iset", 2)))
        elif k == 3: self.emit("%s = %s - %s" % (v, v, self.expr("iset", 1)))
        else: self.emit("%s |= %s" % (v, self.expr("iset", 1)))

    def s_str(self, d):
        self.new_var("str")

    def s_check(self, d):
        self.check()

    def s_try(self, d):
        r = self.r
        k = r.randrange(7)
        self.emit("try:")
        self.ind += 1
        if k == 0:
            z = self.fresh("z"); self.emit("%s = %s %% 3 - 1" % (z, self.expr("int", 1)))
            self.emit("P('div', 10 // %s)" % z)
            exc = "ZeroDivisionError"
        elif k == 1:
            self.emit("P('idx', %s[%s])" % (self.wrap(self.expr("ilist", 1)), self.pick(["0", "5", "-9", "100"])))
            exc = "IndexError"
        elif k == 2:
            self.emit("P('key', %s[%r])" % (self.wrap(self.expr("sdict", 1)), self.pick(KEYS + ["nope"])))
            exc = "KeyError"
        elif k == 3:
            self.emit("P('int', int(%r))" % self.pick(["12", "x1", " 7 ", "-3", "4.5", ""]))
            exc = "ValueError"
        elif k == 4:
            self.emit("raise AppError(%s)" % self.expr("str", 1))
            exc = "AppError"
            self.use_apperror = True
        elif k == 5:
            self.emit("P('typ', %s + %s)" % (self.expr("int", 1), self.pick(["'a'", "None", "[1]", "1.5"])))
            exc = "TypeError"
        else:
            self.emit("P('att', None.%s)" % self.pick(["x", "append", "name"]))
            exc = "AttributeError"
        self.ind -= 1
        v = self.fresh("e")
        self.emit("except %s as %s:" % (exc, v))
        self.ind += 1
        self.emit("print('caught', type(%s).__name__)" % v)
        if exc == "AppError":
            self.emit("P('msg', %s.args[0])" % v)
        if self.chance(0.4):
            mark = len(self.sym().vars)
            self.stmt(d - 1)
            del self.sym().vars[mark:]
        self.ind -= 1
        if self.chance(0.4):
            self.emit("except Exception as %s:" % self.fresh("e"))
            self.ind += 1; self.emit("print('other')"); self.ind -= 1
        if self.chance(0.3):
            self.emit("else:"); self.ind += 1; self.emit("print('noerr')"); self.ind -= 1
        if self.chance(0.4):
            self.emit("finally:"); self.ind += 1; self.emit("print('fin')"); self.ind -= 1

    use_apperror = False

    def s_obj(self, d):
        objs = [(n, k[4:]) for s in self.scopes for n, k in s.vars if k.startswith("obj:")]
        if not objs or self.chance(0.2):
            c = self.pick(self.classes)
            n = self.fresh("o")
            self.emit("%s = %s" % (n, self.ctor_call(c, 2)))
            self.sym().add(n, "obj:" + c.name)
            return
        n, cn = self.pick(objs)
        c = self.cls(cn)
        ints = [f for f, t in self.all_fields(c) if t == "int"]
        ms = self.all_methods(c)
        k = self.r.randrange(3)
        if k == 0 and ints:
            self.emit("%s.%s = %s" % (n, self.pick(ints), self.expr("int", 2)))
        elif k == 1 and ms:
            mn, pts, rt = self.pick(ms)
            self.emit("P(%r, %s.%s(%s))" % ("m" + mn, n, mn, ", ".join(self.expr(p, 1) for p in pts)))
        else:
            self.emit("P('obj', %s)" % self.pick([("%s.%s" % (n, f)) for f, t in self.all_fields(c)] or ["0"]))

    def ctor_call(self, c, d):
        args = []
        chain = []
        k = c
        while k is not None:
            chain.insert(0, k)
            k = self.cls(k.parent) if k.parent else None
        for k in chain:
            for f, t in k.fields:
                args.append(self.expr(t, d))
        return "%s(%s)" % (c.name, ", ".join(args))

    # ---- program parts -----------------------------------------------
    def gen_class(self):
        r = self.r
        name = self.pick([n for n in CLASS_NAMES if n not in [c.name for c in self.classes]]) if len(self.classes) < len(CLASS_NAMES) else self.fresh("K")
        parent = self.pick(self.classes).name if self.classes and self.chance(0.4) else None
        c = Cls(name, parent)
        used = set(f for f, _ in (self.all_fields(self.cls(parent)) if parent else []))
        for f in r.sample([f for f in FIELD_NAMES if f not in used], r.randint(1, 3)):
            t = "str" if f in ("name", "tag", "kind") else ("ilist" if f in ("items", "vals") else self.pick(["int", "int", "float"]))
            c.fields.append((f, t))
        self.classes.append(c)
        self.emit("class %s%s:" % (name, "(%s)" % parent if parent else ""))
        self.ind += 1
        if self.chance(0.4):
            self.emit("count = 0")
        allf = self.all_fields(c)
        own = c.fields
        self.emit("def __init__(self%s):" % "".join(", " + f for f, _ in allf))
        self.ind += 1
        if parent:
            pf = self.all_fields(self.cls(parent))
            self.emit("super().__init__(%s)" % ", ".join(f for f, _ in pf))
        for f, t in own:
            self.emit("self.%s = %s" % (f, f if t != "ilist" else "list(%s)" % f))
        self.ind -= 1
        sc = Sym()
        for i in range(r.randint(1, 3)):
            mt = self.pick(["int", "int", "float", "str", "bool"])
            mn = "m_%s_%d" % (mt, i)
            pts = [self.pick(["int", "int", "float"]) for _ in range(r.randint(0, 2))]
            self.emit("def %s(self%s):" % (mn, "".join(", p%d" % j for j in range(len(pts)))))
            self.ind += 1
            self.scopes.append(Sym())
            self.in_func = True
            for j, pt in enumerate(pts):
                self.sym().add("p%d" % j, pt)
            for f, t in self.all_fields(c):
                self.sym().add("self." + f, t)
            self.func_body(mt, 2)
            self.in_func = False
            self.scopes.pop()
            self.ind -= 1
            c.methods.append((mn, pts, mt))
        if self.on("dunders"):
            if self.chance(0.5):
                self.emit("def __str__(self):"); self.ind += 1
                self.emit("return %r + str(%s)" % (name, "self." + ([f for f, t in allf if t == "int"] or ["x"])[0] if [f for f, t in allf if t == "int"] else "0"))
                self.ind -= 1
                c.dunders.add("str")
            ints = [f for f, t in allf if t == "int"]
            if ints and self.chance(0.5):
                self.emit("def __eq__(self, o):"); self.ind += 1
                self.emit("return self.%s == o.%s" % (ints[0], ints[0])); self.ind -= 1
                self.emit("def __lt__(self, o):"); self.ind += 1
                self.emit("return self.%s < o.%s" % (ints[0], ints[0])); self.ind -= 1
                c.dunders.add("eq")
        self.ind -= 1
        self.emit("")

    def func_body(self, ret, n):
        for _ in range(self.r.randint(1, n)):
            self.stmt(1)
        self.emit("return %s" % self.expr(ret, 2))

    def gen_func(self):
        r = self.r
        rt = self.pick(["int", "int", "float", "str", "ilist", "bool", "sdict"])
        name = self.fresh("f")
        pts = [self.pick(["int", "int", "float", "str", "ilist"]) for _ in range(r.randint(0, 3))]
        ndef = r.randint(0, min(2, len(pts))) if self.on("defaults_kwargs") else 0
        params = []
        for i, pt in enumerate(pts):
            p = "a%d" % i
            if i >= len(pts) - ndef:
                params.append("%s=%s" % (p, "None" if pt == "ilist" else self.lit(pt)))
            else:
                params.append(p)
        self.emit("def %s(%s):" % (name, ", ".join(params)))
        self.ind += 1
        self.scopes.append(Sym())
        saved_loop = self.loop_depth
        self.loop_depth = 0
        for i, pt in enumerate(pts):
            self.sym().add("a%d" % i, pt)
            self.readonly.add("a%d" % i)
            if i >= len(pts) - ndef and pt == "ilist":
                self.emit("if a%d is None:" % i); self.ind += 1; self.emit("a%d = [1, 2]" % i); self.ind -= 1
        self.func_body(rt, 3)
        for i in range(len(pts)):
            self.readonly.discard("a%d" % i)
        self.loop_depth = saved_loop
        self.scopes.pop()
        self.ind -= 1
        self.emit("")
        self.funcs.append((name, pts, rt, ndef))

    def gen_extras(self):
        r = self.r
        if self.on("generators") and self.chance(0.5):
            g = self.fresh("g")
            self.emit("def %s(n):" % g); self.ind += 1
            self.emit("for i in range(n):"); self.ind += 1
            self.emit("if i %% %d:" % r.randint(2, 3)); self.ind += 1
            self.emit("yield i * %d" % r.randint(1, 5)); self.ind -= 2
            self.emit("yield -1"); self.ind -= 1
            self.emit("")
            self.emit("P('gen', list(%s(%d)))" % (g, r.randint(0, 9)))
        if self.on("closures") and self.chance(0.6):
            m = self.fresh("mk")
            self.emit("def %s(step):" % m); self.ind += 1
            self.emit("n = 0")
            self.emit("def inc(k=1):"); self.ind += 1
            self.emit("nonlocal n"); self.emit("n += step * k"); self.emit("return n"); self.ind -= 1
            self.emit("return inc"); self.ind -= 1
            self.emit("")
            c = self.fresh("cl")
            self.emit("%s = %s(%d)" % (c, m, r.randint(1, 5)))
            self.emit("%s()" % c)
            self.emit("P('clo', [%s(), %s(3)])" % (c, c))
        if self.on("recursion") and self.chance(0.5):
            fn = self.fresh("rec")
            self.emit("def %s(n):" % fn); self.ind += 1
            self.emit("return 1 if n <= 1 else (n %% 5 + %s(n - 1) + %s(n - 2)) %% 100003" % (fn, fn)); self.ind -= 1
            self.emit("")
            self.emit("P('rec', %s(%d))" % (fn, r.randint(1, 16)))

    def gen_rand(self):
        r = self.r
        self.emit("import math")
        self.emit("")
        self.emit("class AppError(Exception):")
        self.ind += 1; self.emit("pass"); self.ind -= 1
        self.emit("")
        for _ in range(r.randint(0, 3)):
            self.gen_class()
        for _ in range(r.randint(1, 4)):
            self.gen_func()
        self.gen_extras()
        for _ in range(r.randint(3, 5)):
            self.new_var(self.pick(["int", "float", "str", "ilist", "sdict", "iset", "bool"]))
        for c in self.classes:
            if self.chance(0.7):
                n = self.fresh("o")
                self.emit("%s = %s" % (n, self.ctor_call(c, 2)))
                self.sym().add(n, "obj:" + c.name)
        for _ in range(r.randint(25, 60)):
            self.stmt(2)
            if self.chance(0.25):
                self.check()
        for n, t in list(self.sym().vars):
            if not t.startswith("obj:"):
                self.emit("P(%r, %s)" % ("end_" + n, n if t != "iset" else "sorted(%s)" % n))
        self.emit("print('CHK', chk)")

    # ---- game-shaped programs ----------------------------------------
    def gen_game(self):
        r = self.r
        t = r.randrange(4)
        self.emit("class Rng:")
        self.emit("    def __init__(self, seed):")
        self.emit("        self.s = seed")
        self.emit("    def next(self, n):")
        self.emit("        self.s = (self.s * 1103515245 + 12345) % 2147483648")
        self.emit("        return (self.s >> 8) % n")
        self.emit("    def f(self):")
        self.emit("        return self.next(10000) / 10000.0")
        self.emit("")
        self.emit("rng = Rng(%d)" % r.randint(1, 10 ** 6))
        if t == 0: self.game_entities()
        elif t == 1: self.game_grid()
        elif t == 2: self.game_machine()
        else: self.game_particles()
        self.emit("print('CHK', chk)")

    def game_entities(self):
        r = self.r
        W, H_ = r.randint(20, 80), r.randint(20, 80)
        n = r.randint(3, 12)
        frames = r.randint(10, 60)
        self.emit("""
class Entity:
    kind = "entity"
    def __init__(self, x, y, vx, vy, hp):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.hp = hp
    def alive(self):
        return self.hp > 0
    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.x < 0 or self.x > %(W)d:
            self.vx = -self.vx
            self.x = max(0.0, min(%(W)d.0, self.x))
        if self.y < 0 or self.y > %(H)d:
            self.vy = -self.vy
            self.y = max(0.0, min(%(H)d.0, self.y))
    def dist2(self, o):
        dx = self.x - o.x
        dy = self.y - o.y
        return dx * dx + dy * dy
    def __str__(self):
        return "%%s(%%d,%%d,%%d)" %% (self.kind, int(self.x), int(self.y), self.hp)

class Player(Entity):
    kind = "player"
    def __init__(self, x, y):
        super().__init__(x, y, 1.5, 0.5, 100)
        self.score = 0
    def update(self, dt):
        super().update(dt)
        self.score += 1

class Enemy(Entity):
    kind = "enemy"
    def __init__(self, x, y, vx, vy, power):
        super().__init__(x, y, vx, vy, 20 + power)
        self.power = power
        self.state = "idle"
    def update(self, dt):
        super().update(dt)
        if self.state == "idle" and self.hp < 15:
            self.state = "flee"
        elif self.state == "flee":
            self.vx = self.vx * 1.01

world = [Player(%(W)d / 2.0, %(H)d / 2.0)]
for i in range(%(N)d):
    world.append(Enemy(rng.f() * %(W)d, rng.f() * %(H)d, rng.f() * 4 - 2, rng.f() * 4 - 2, rng.next(10)))
events = 0
for frame in range(%(F)d):
    for e in world:
        e.update(0.5)
    player = world[0]
    for e in list(world):
        if e is not player and e.dist2(player) < 25.0:
            e.hp -= 7
            player.hp -= 1
            events += 1
    world = [e for e in world if e.alive()]
    if not player.alive():
        break
    if frame %% 7 == 0:
        mix(len(world) * 31 + events)
        print("frame", frame, len(world), events, round(player.x, 3), round(player.y, 3), player.hp)
for e in world:
    print(str(e))
    mix(int(e.x * 100) %% 1000 + e.hp)
""" % {"W": W, "H": H_, "N": n, "F": frames})

    def game_grid(self):
        r = self.r
        R_, C = r.randint(5, 14), r.randint(5, 14)
        self.emit("""
ROWS = %(R)d
COLS = %(C)d
grid = []
for i in range(ROWS):
    row = []
    for j in range(COLS):
        row.append(1 if rng.next(100) < %(P)d else 0)
    grid.append(row)
grid[0][0] = 0
grid[ROWS - 1][COLS - 1] = 0

def neighbors(r, c):
    out = []
    for dr, dc in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
        nr = r + dr
        nc = c + dc
        if 0 <= nr < ROWS and 0 <= nc < COLS and grid[nr][nc] == 0:
            out.append((nr, nc))
    return out

def bfs(start):
    dist = {start: 0}
    queue = [start]
    while queue:
        cur = queue.pop(0)
        for nb in neighbors(cur[0], cur[1]):
            if nb not in dist:
                dist[nb] = dist[cur] + 1
                queue.append(nb)
    return dist

dist = bfs((0, 0))
print("reached", len(dist), (ROWS - 1, COLS - 1) in dist)
far = 0
for k in dist:
    if dist[k] > far:
        far = dist[k]
print("far", far)
mix(len(dist) * 7 + far)
seen = set()
regions = 0
for i in range(ROWS):
    for j in range(COLS):
        if grid[i][j] == 0 and (i, j) not in seen:
            regions += 1
            stack = [(i, j)]
            seen.add((i, j))
            while stack:
                cur = stack.pop()
                for nb in neighbors(cur[0], cur[1]):
                    if nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
print("regions", regions, len(seen))
mix(regions * 101 + len(seen))
for row in grid:
    print("".join("#" if v else "." for v in row))
""" % {"R": R_, "C": C, "P": r.randint(10, 40)})

    def game_machine(self):
        r = self.r
        self.emit("""
transitions = {
    "idle": {"move": "walk", "hit": "hurt", "rest": "idle"},
    "walk": {"stop": "idle", "hit": "hurt", "jump": "air", "move": "walk"},
    "air": {"land": "walk", "hit": "hurt"},
    "hurt": {"rest": "idle", "move": "walk"},
}
events = ["move", "stop", "hit", "jump", "land", "rest"]
state = "idle"
counts = {}
inventory = {}
log = []
for step in range(%(N)d):
    ev = events[rng.next(len(events))]
    nxt = transitions[state].get(ev)
    if nxt is None:
        counts["ignored"] = counts.get("ignored", 0) + 1
        continue
    counts[nxt] = counts.get(nxt, 0) + 1
    if nxt == "hurt":
        inventory["hp"] = inventory.get("hp", 100) - rng.next(15)
    elif nxt == "air":
        inventory.setdefault("jumps", 0)
        inventory["jumps"] += 1
    state = nxt
    log.append(state[0] + str(step %% 10))
    if len(log) > 8:
        log.pop(0)
print(state, sorted(counts.items()) if False else [[k, counts[k]] for k in sorted(counts)])
print([[k, inventory[k]] for k in sorted(inventory)])
print("".join(log))
mix(sum(counts.values()) * 13 + sum(inventory.values()))
""" % {"N": r.randint(30, 400)})

    def game_particles(self):
        r = self.r
        self.emit("""
class Particle:
    def __init__(self, x, y, vx, vy, life):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.life = life

def step(ps, dt, g):
    out = []
    for p in ps:
        p.vy += g * dt
        p.x += p.vx * dt
        p.y += p.vy * dt
        if p.y > 100.0:
            p.y = 100.0
            p.vy = -p.vy * 0.5
        p.life -= 1
        if p.life > 0:
            out.append(p)
    return out

ps = []
for i in range(%(N)d):
    ps.append(Particle(rng.f() * 50, rng.f() * 20, rng.f() * 4 - 2, rng.f() * 2, 5 + rng.next(%(L)d)))
total = 0.0
for frame in range(%(F)d):
    ps = step(ps, 0.1, 9.8)
    if frame %% 5 == 0 and ps:
        sx = 0.0
        for p in ps:
            sx += p.x
        total += sx
        print(frame, len(ps), round(sx / len(ps), 4), round(ps[0].y, 4))
        mix(len(ps) * 17 + int(sx) %% 1000)
print(round(total, 3))
""" % {"N": r.randint(5, 80), "L": r.randint(5, 60), "F": r.randint(10, 80)})


def generate(seed, kind="mix"):
    g = Gen(seed, kind)
    if kind == "mix":
        kind = "game" if g.r.random() < 0.3 else "rand"
    g.out.append(PROLOGUE)
    if kind == "game":
        g.gen_game()
    else:
        g.gen_rand()
    return "\n".join(g.out) + "\n"


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--features":
        for k, (on, snip) in FEATURES.items():
            print("%-18s %s" % (k, "on" if on else "off"))
        sys.exit(0)
    kind = "mix"
    if "--kind" in args:
        kind = args[args.index("--kind") + 1]
    sys.stdout.write(generate(int(args[0]), kind))
