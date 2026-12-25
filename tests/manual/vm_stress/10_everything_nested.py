# A little of everything inside everything: generators that hold context managers, closures in dicts, classes made in loops, sorting with ties.
import collections, contextlib, functools, heapq, itertools, operator
events = []
@contextlib.contextmanager
def span(name, *, quiet=False):
    events.append("+" + name)
    try: yield name.upper()
    except LookupError as e:
        events.append("!" + type(e).__name__)
        if not quiet: raise
    finally: events.append("-" + name)
def reader(rows):
    with span("reader") as n:
        for i, row in enumerate(rows):
            with span(f"row{i}", quiet=i % 2 == 1):
                yield n, row["v"]
print(list(itertools.islice(reader([{"v": 1}, {"v": 2}]), 5)), events); events.clear()
r = reader([{"v": 1}, {}, {"v": 3}, {}]); print(next(r), next(r), events); r.close(); print(events); events.clear()
try: print(list(reader([{}, {"v": 1}])))
except KeyError as e: print("KeyError", e, events)
events.clear()
class Meta:
    seen = collections.OrderedDict()
    def __init_subclass__(cls, **k): Meta.seen[cls.__name__] = k
def make(n):
    class P(Meta, order=n):
        size = n
        def area(self, k=n): return self.size * k
        @functools.cached_property
        def slow(self): events.append(n); return n * n
    return P
ps = [make(i)() for i in range(4)]
print([p.area() for p in ps], [p.area(10) for p in ps], [p.slow + p.slow for p in ps], events, Meta.seen)
table = {op: functools.partial(f, 12) for op, f in (("+", operator.add), ("-", operator.sub), ("max", max), ("%", operator.mod))}
print({k: f(5) for k, f in table.items()}, {k: [g(i) for i in (1, 2)] for k, g in {n: (lambda x, n=n: x ** n) for n in range(4)}.items()})
people = [("Ann", 31), ("Bob", 25), ("Cid", 31), ("Dee", 25), ("Eve", 40)]
print(sorted(people, key=lambda p: -p[1]), sorted(people, key=operator.itemgetter(1), reverse=True), max(people, key=lambda p: p[1])[0], min(people, key=lambda p: (p[1], p[0])))
groups = collections.defaultdict(lambda: collections.defaultdict(list))
for i, (name, age) in enumerate(people * 3): groups[age][i % 2].append(name[0])
print({a: {k: "".join(v) for k, v in g.items()} for a, g in sorted(groups.items())})
def flatten(d, pre=()):
    for k, v in d.items():
        if isinstance(v, dict): yield from flatten(v, (*pre, k))
        else: yield ".".join(map(str, (*pre, k))), v
tree = {"a": {"b": {"c": 1, "d": [2, {"e": 3}]}, "f": None}, "g": {}, 1: {2: {3: 4}}}; print(dict(flatten(tree)))
class Graph(collections.defaultdict):
    def __init__(self): super().__init__(set)
    def link(self, a, b): self[a].add(b); self[b].add(a); return self
    def path(self, a, b):
        q, seen = collections.deque([(a,)]), {a}
        while q:
            p = q.popleft()
            if p[-1] == b: return p
            for n in sorted(self[p[-1]] - seen): seen.add(n); q.append(p + (n,))
g = Graph(); [g.link(i, j) for i in range(30) for j in (i * 2, i + 7) if j < 30]; print(g.path(1, 29), g.path(0, 23), g.path(0, 99))
def retry(times, *errors):
    def deco(f):
        @functools.wraps(f)
        def inner(*a, **k):
            for attempt in itertools.count(1):
                try: return f(*a, attempt=attempt, **k), attempt
                except errors as e:
                    if attempt >= times: raise RuntimeError(f"{f.__name__} gave up: {e}") from e
        return inner
    return deco
@retry(3, ValueError, KeyError)
def shaky(n, *, attempt):
    if attempt < n: raise (ValueError if attempt % 2 else KeyError)(f"try {attempt}")
    return n * 10
print(shaky(1), shaky(3))
try: shaky(9)
except RuntimeError as e: print(e, "|", repr(e.__cause__))
def merge(*its):
    h = []
    for i, it in enumerate(map(iter, its)):
        for v in it: heapq.heappush(h, (v, i, it)); break
    while h:
        v, i, it = h[0]; yield v
        try: heapq.heapreplace(h, (next(it), i, it))
        except StopIteration: heapq.heappop(h)
print(list(merge([1, 4, 9], (2, 4), range(3, 6), [])), sum(merge(*[range(i, 500, 7) for i in range(7)])))
state = {"n": 0}
def bump(): state["n"] += 1; return state["n"]
print([bump() for _ in range(3) if bump() % 2], [bump() if bump() > 9 else -bump() for _ in range(3)], state, [x := 5, x + 1, (y := x * 2)], x, y)
matrix = [[(r * c) % 5 for c in range(5)] for r in range(5)]; print([*map(list, zip(*matrix[::-1]))][1], [row[i] for i, row in enumerate(matrix)], sum(itertools.chain(*matrix)))
print("".join(f"{n:>3}" if n % 5 else "\n" + str(n) for n in range(1, 16)), "%(a)s-%(b)03d" % {"a": "x", "b": 7}, "{:<6}|{:>+6.1f}|{:^7,}".format("ab", 2.55, 1234), sep="\n")
