# Generators as tasks, pipelines, recursion through yield from, closures over loop variables, many alive at once.
from collections import deque
import itertools
class Sched:
    def __init__(self): self.ready, self.wait, self.log, self.now = deque(), [], [], 0
    def spawn(self, name, g): self.ready.append((name, g, None))
    def run(self):
        while self.ready or self.wait:
            if not self.ready:
                self.wait.sort(key=lambda w: (w[0], w[1])); t, name, g = self.wait.pop(0); self.now = t; self.ready.append((name, g, t))
            name, g, val = self.ready.popleft()
            try: r = g.send(val)
            except StopIteration as e: self.log.append((self.now, name, "end", e.value)); continue
            except ValueError as e: self.log.append((self.now, name, "died", str(e))); continue
            if isinstance(r, tuple) and r[0] == "sleep": self.wait.append((self.now + r[1], name, g))
            elif callable(r): self.spawn(name + "'", r()); self.ready.append((name, g, "spawned"))
            else: self.ready.append((name, g, r * 2 if r else None))
def worker(n, k):
    total = 0
    for i in range(k):
        now = yield ("sleep", n + i)
        got = yield i + 1
        total += now * got
        if total > 400: raise ValueError(f"total {total}")
    return total
def boss():
    r = yield lambda: worker(2, 2)
    x = yield from worker(1, 2)
    return r, x
s = Sched()
for i in range(5): s.spawn("w%d" % i, worker(i, 3 + i))
s.spawn("boss", boss()); s.run()
for l in s.log: print(*l)
def walk(t):
    if isinstance(t, (list, tuple)):
        for x in t: yield from walk(x)
    else: yield t
def nest(n): return [n, nest(n - 1), (n,)] if n else []
print(sum(walk(nest(60))), list(walk([1, [2, (3, [4, []]), 5], "ab"])))
def hanoi(n, a="A", b="B", c="C"):
    if n: yield from hanoi(n - 1, a, c, b); yield a + c; yield from hanoi(n - 1, b, a, c)
print(sum(1 for _ in hanoi(11)), " ".join(hanoi(3)))
def primes():
    seen = {}
    for n in itertools.count(2):
        if n in seen:
            for p in seen.pop(n): seen.setdefault(n + p, []).append(p)
        else: seen[n * n] = [n]; yield n
print(list(itertools.takewhile(lambda p: p < 60, primes())), next(itertools.islice(primes(), 2000, None)))
def sieve(g):
    while True:
        try: p = next(g)
        except StopIteration: return
        yield p
        g = (lambda p, g: (x for x in g if x % p))(p, g)
print(list(sieve(iter(range(2, 200))))[-5:])
def lines(t): yield from t.split("\n")
def strip(g): return (l.strip() for l in g)
def nonempty(g): return filter(None, g)
def num(g): return enumerate(g, 1)
print([f"{n}:{l}" for n, l in num(nonempty(strip(lines(" a \n\n b\n  \nc"))))])
class Tree:
    def __init__(self, v, l=None, r=None): self.v, self.l, self.r = v, l, r
    def add(self, v):
        side = "l" if v < self.v else "r"
        k = getattr(self, side)
        if k: k.add(v)
        else: setattr(self, side, Tree(v))
    def __iter__(self):
        if self.l: yield from self.l
        yield self.v
        if self.r: yield from self.r
t = Tree(50)
for i in range(1, 120): t.add(i * 37 % 101)
l = list(t); print(l == sorted(l), len(l), l[:5], [*zip(t, t)][:2], 36 in t, max(t), dict(zip(t, itertools.count()))[50])
fs = [lambda i=i: i for i in range(3)] + [lambda: i for i in range(3)]; print([f() for f in fs])
def many():
    x = yield
    acc = []
    while x is not None:
        try: acc.append(x); x = yield len(acc)
        finally: acc.append(-1)
    yield acc
gs = [many() for _ in range(500)]
for g in gs: next(g)
for r in range(4): last = [g.send(r + j) for j, g in enumerate(gs)]
print(last[:3], sum(sum(g.send(None)) for g in gs))
g = (x for x in [1, 2, 3]); print(next(g), sum(g), list(g), next(g, "none"))
def reent():
    yield next(me)
me = reent()
try: next(me)
except ValueError as e: print(e)
def tee(it, n=2):
    it = iter(it); qs = [deque() for _ in range(n)]
    def g(q):
        while True:
            if not q:
                try: v = next(it)
                except StopIteration: return
                for o in qs: o.append(v)
            yield q.popleft()
    return [g(q) for q in qs]
a, b = tee(range(6)); print(next(a), next(a), list(b), list(a))
