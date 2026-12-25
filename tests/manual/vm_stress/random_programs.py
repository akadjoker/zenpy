#!/usr/bin/env python3
"""Random programs, the same text run by python3 and by zen; every difference is kept.

  random_programs.py --zen PATH [--count 200] [--seed 1] [--keep FOLDER]

Statements nest (if, for, while, try with every clause, with, match), functions take defaults, * and **, generators return values,
closures write with nonlocal, classes have operators. Every program prints as it goes; numbers stay under 2**40."""
import argparse, os, random, subprocess, sys, tempfile

HEAD = '''
class Box:
    made = 0
    def __init__(self, v): self.v = v; Box.made += 1
    def __add__(self, o): return Box(cut(self.v + (o.v if isinstance(o, Box) else o)))
    def __radd__(self, o): return Box(cut(o + self.v))
    def __eq__(self, o): return isinstance(o, Box) and self.v == o.v
    def __lt__(self, o): return self.v < (o.v if isinstance(o, Box) else o)
    def __hash__(self): return self.v
    def __len__(self): return abs(self.v) % 4
    def __getitem__(self, i):
        if i >= 3: raise IndexError(i)
        return self.v + i
    def __repr__(self): return f"B{self.v}"
    def __call__(self, x=1, *a, k=2): return cut(num(x) + self.v * k + len(a))
class Ctx:
    def __init__(self, n, eat): self.n, self.eat = n, eat
    def __enter__(self): print("in", self.n); return self.n
    def __exit__(self, t, v, tb): print("out", self.n, t.__name__ if t else None); return self.eat and t is not None and t is not GeneratorExit
def cut(x): return x % 1000003 if isinstance(x, int) else x
def num(x): return cut(x) if isinstance(x, int) else x.v if isinstance(x, Box) else len(x) if isinstance(x, (str, list, tuple, dict)) else 0
def seq(x): return x if isinstance(x, (list, tuple)) else list(x) if isinstance(x, (dict, str)) else [x]
'''
ERRORS = ["ValueError", "KeyError", "TypeError", "IndexError", "ZeroDivisionError", "LookupError", "Exception"]


class Maker:
    def __init__(self, r):
        self.r, self.out, self.fns, self.n, self.budget = r, [], [], 0, 70

    def name(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def line(self, d, text): self.out.append("    " * d + text)

    def expr(self, v, d=0):
        r = self.r
        if d > 3 or r.random() < .25:
            return r.choice(v) if v and r.random() < .7 else r.choice(["0", "1", "2", "-3", "7", "'ab'", "[]", "(1, 2)", "None", "True", "Box(4)", "{'a': 1}"])
        e = lambda: self.expr(v, d + 1)
        k = r.randrange(26)
        i = self.name("i")
        if k < 5: return f"cut(num({e()}) {r.choice('+-*')} num({e()}))"
        if k == 5: return f"(num({e()}) {r.choice(['//', '%'])} num({e()}))"
        if k == 6: return f"[{e()}, {e()}, *seq({e()})]"
        if k == 7: return f"({e()}, {e()})"
        if k == 8: return f"({e()} if {e()} else {e()})"
        if k == 9: return f"({e()} {r.choice(['and', 'or'])} {e()})"
        if k == 10: return f"[{self.plain(v + [i], d)} for {i} in seq({self.plain(v, d)})[:4]{r.choice(['', f' if {i}'])}]"
        if k == 11: return "{" + f"str({e()}): {e()}, 'k': {e()}, **" + "{'z': " + e() + "}}"
        if k == 12: return f"(lambda {i}, *a, q={e()}: {self.plain(v + [i, 'a', 'q'], d)})({e()}, {e()})"
        if k == 13: return f"seq({e()})[{r.choice(['0', '-1', '1:', '::-1', ':2', '5', '1'])}]"
        if k == 14: return f"(num({e()}) {r.choice(['<', '<=', '==', '!=', '>'])} num({e()}) {r.choice(['<', '>='])} num({e()}))"
        if k == 15 and self.fns: return self.call(v, d)
        if k == 16 and v: w = r.choice(v); return f"({w} := {e()})" if d and "lambda" not in w and w[0] == "v" and not self.nowalrus else w
        if k == 17: return f"sum(num({i}) for {i} in seq({self.plain(v, d)}))"
        if k == 18: return f"sorted(map(num, seq({e()})), key=lambda {i}: -{i})"
        if k == 19: return f"f\"{{{r.choice(v) if v else 1}!r:>5}}|{{num({r.choice(v) if v else 2}):04d}}\""
        if k == 20: return f"Box(num({e()}))({e()}, k=num({e()}) % 5)"
        if k == 21: return f"(Box(num({e()})) + num({e()}))"
        if k == 22: return f"dict(zip('abc', seq({e()})))"
        if k == 23: return f"max([num({e()}), num({e()})], key=lambda {i}: ({i} % 7, {i}))"
        if k == 24: return f"(not {e()})"
        return f"tuple(reversed(seq({e()})))"

    nowalrus = False

    def plain(self, v, d):
        """An expression without :=, for the places where Python does not take one."""
        was, self.nowalrus = self.nowalrus, True
        try: return self.expr(v, d + 1)
        finally: self.nowalrus = was

    def call(self, v, d):
        name, params, star, gen = self.r.choice(self.fns)
        args = [self.expr(v, d + 2) for _ in params]
        if params and self.r.random() < .3: args[-1] = f"{params[-1]}={args[-1]}"
        elif star and self.r.random() < .6: args.append(f"*seq({self.expr(v, d + 2)})[:3]")
        text = f"{name}({', '.join(args)})"
        return f"drain({text})" if gen else text

    def block(self, v, d, ctx):
        for _ in range(self.r.randint(1, 4)): self.stmt(v, d, ctx)

    def stmt(self, v, d, ctx):
        r = self.r
        self.budget -= 1
        k = r.randrange(24) if d < 5 and self.budget > 0 else r.randrange(7)
        e = lambda: self.expr(v)
        if k < 3:
            t = r.choice(v) if v and r.random() < .5 and not ctx.get("ro") else self.name("v")
            if t[0] != "v": t = self.name("v")
            self.line(d, f"{t} = {e()}")
            if t not in v: v.append(t)
        elif k == 3: self.line(d, f"print({e()}, {e()})")
        elif k == 4 and v:
            t = r.choice(v)
            if t[0] == "v": self.line(d, f"{t} = num({t}); {t} {r.choice(['+=', '-=', '*='])} num({e()}); {t} = cut({t})")
            else: self.line(d, f"print({t})")
        elif k == 5:
            a, b = self.name("v"), self.name("v")
            self.line(d, f"{a}, {r.choice(['', '*'])}{b} = {e()}, {e()}"); v += [a, b]
        elif k == 6:
            c = r.random()
            if ctx.get("loop") and c < .4: self.line(d, f"if num({e()}) % 3 == 1: {r.choice(['break', 'continue'])}")
            elif ctx.get("fn") and c < .7: self.line(d, f"if num({e()}) % 4 == 1: return {r.choice([e(), e() + ', ' + e(), ''])}")
            elif c < .85: self.line(d, f"if num({e()}) % 5 == 2: raise {r.choice(ERRORS)}({e()})")
            elif ctx.get("gen"): t = self.name("v"); self.line(d, f"{t} = yield {e()}"); v.append(t)
            else: self.line(d, "pass")
        elif k < 10:
            self.line(d, f"if {e()}:"); self.block(v[:], d + 1, ctx)
            if r.random() < .5: self.line(d, "else:"); self.block(v[:], d + 1, ctx)
        elif k < 13:
            i = self.name("i")
            self.line(d, r.choice([f"for {i} in range({r.randint(1, 5)}):", f"for {i} in seq({e()})[:5]:", f"for {i}, w{i} in enumerate(seq({e()})[:4]):"]))
            self.block(v + [i], d + 1, {**ctx, "loop": True})
            if r.random() < .3: self.line(d, "else:"); self.block(v[:], d + 1, ctx)
        elif k == 13:
            n = self.name("n"); self.line(d, f"{n} = 0"); self.line(d, f"while {n} < {r.randint(1, 5)}:"); self.line(d + 1, f"{n} += 1")
            self.block(v + [n], d + 1, {**ctx, "loop": True})
        elif k < 18:
            self.line(d, "try:"); self.block(v[:], d + 1, ctx)
            some = r.random()
            if some < .8:
                x = self.name("x"); self.line(d, f"except {r.choice(['(KeyError, ValueError)', *ERRORS])} as {x}:"); self.line(d + 1, f"print('caught', type({x}).__name__)"); self.block(v[:], d + 1, ctx)
                if r.random() < .3: self.line(d, "else:"); self.block(v[:], d + 1, ctx)
            if some > .6: self.line(d, "finally:"); self.line(d + 1, f"print('fin{self.n}')"); self.block(v[:], d + 1, {**ctx, "loop": False, "fn": ctx.get("fn") if r.random() < .2 else None})
        elif k == 18:
            c = self.name("c"); self.line(d, f"with Ctx({self.n}, {r.random() < .3}) as {c}:"); self.block(v + [c], d + 1, ctx)
        elif k == 19:
            self.line(d, f"match {e()}:")
            for p in r.sample(["[a, b]", "[a, *b]", "0 | 1 | 2", "str() as a", "{'k': a, **b}", "Box(v=a)", "(a, (b, _))", "None", "int(a) if a > 5"], 3):
                self.line(d + 1, f"case {p}:"); names = [n for n in "ab" if n in p.replace("str", "").replace("case", "").split(" if")[0].replace("Box", "")]
                self.line(d + 2, f"print('case', {', '.join(names) or 0})"); self.block(v + names, d + 2, ctx)
            self.line(d + 1, "case _:"); self.block(v[:], d + 2, ctx)
        elif k < 22: self.func(v, d)
        else: self.line(d, f"print({self.call(v, 0) if self.fns else e()})")

    def func(self, v, d):
        r = self.r
        f = self.name("f"); params = [self.name("p") for _ in range(r.randint(0, 3))]; star = r.random() < .3; gen = r.random() < .35
        sig = [p + (f"={self.expr(v, 2)}" if i == len(params) - 1 and r.random() < .5 else "") for i, p in enumerate(params)] + (["*rest"] if star else [])
        self.line(d, f"def {f}({', '.join(sig)}):")
        inner = params + (["rest"] if star else [])
        self.line(d + 1, f"depth[0] += 1\n{'    ' * (d + 1)}if depth[0] > 300: raise ValueError('budget')")
        outer = [x for x in v if x[0] == "v"] if d else []
        if outer and r.random() < .5:
            t = r.choice(outer); self.line(d + 1, f"nonlocal {t}"); self.line(d + 1, f"{t} = {self.expr(inner, 2)}"); inner.append(t)
        for _ in range(r.randint(1, 4)): self.stmt(inner, d + 1, {"fn": True, "gen": gen})
        if gen: self.line(d + 1, f"yield {self.expr(inner)}")
        self.line(d + 1, f"return {self.expr(inner)}{', ' + self.expr(inner) if r.random() < .4 else ''}")
        self.fns = [x for x in self.fns if x[4:] or True] + [(f, params, star, gen)]

    def program(self):
        self.line(0, HEAD + '''depth = [0]
def drain(g):
    got = []
    try:
        got.append(next(g))
        while len(got) < 9: got.append(g.send(len(got)))
    except StopIteration as e: return got, e.value
    g.close()
    return got''')
        for part in range(5):
            self.budget = 45; self.fns = []
            f = self.name("main")
            self.line(0, f"def {f}():"); v = []
            for _ in range(6): self.stmt(v, 1, {"fn": True})
            self.line(1, f"return {', '.join(v[:6]) or 0}")
            self.line(0, f"try: print({f}())\nexcept Exception as e: print('E', type(e).__name__)\ndepth[0] = 0")
        return "\n".join(self.out) + "\n"


a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--zen", required=True); a.add_argument("--count", type=int, default=200); a.add_argument("--seed", type=int, default=1); a.add_argument("--keep", default="")
a = a.parse_args()
work = a.keep or tempfile.mkdtemp()
os.makedirs(work, exist_ok=True)
same = invalid = 0
bad = []
for seed in range(a.seed, a.seed + a.count):
    path = os.path.join(work, f"p{seed}.py")
    with open(path, "w") as f: f.write(Maker(random.Random(seed)).program())
    outs = []
    for cmd in ([sys.executable, "-W", "ignore", path], [a.zen, path]):
        try: p = subprocess.run(cmd, capture_output=True, timeout=10); outs.append((p.returncode, p.stdout, p.stderr))
        except subprocess.TimeoutExpired: outs.append(("time", b"", b""))
        if len(outs) == 1 and outs[0][0] != 0: break
    if len(outs) == 1: invalid += 1; first = outs[0][2][-200:]; os.remove(path); continue
    if outs[0][1] == outs[1][1] and outs[1][0] == 0: same += 1; os.remove(path); continue
    err = outs[1][2].decode("utf8", "replace").strip().split("\n")
    x, y = outs[0][1].decode().split("\n"), outs[1][1].decode("utf8", "replace").split("\n")
    at = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
    bad.append(seed); print(f"DIFF seed {seed} exit {outs[1][0]} line {at}: {x[at:at + 1]} / {y[at:at + 1]} {err[0][:140]}"[:420])
print(f"{same} same, {len(bad)} differ, {invalid} not valid in python3" + (f" ({first.decode()!r})" if invalid else ""), "| programs in", work if bad else "-")
sys.exit(bool(bad))
