# Event system / tiny retained-mode UI: callbacks in lists and dicts, closures
# created in loops (late binding vs default capture), nested nonlocal state,
# decorators with state, handlers that unsubscribe themselves while firing.
class Bus:
    def __init__(self):
        self.handlers = {}
        self.fired = 0
    def on(self, name, fn):
        self.handlers.setdefault(name, []).append(fn)
        return fn
    def off(self, name, fn):
        hs = self.handlers.get(name, [])
        if fn in hs:
            hs.pop(hs.index(fn))   # zen: list.remove(x) removes by INDEX (bug 11)
    def emit(self, name, *args):
        self.fired += 1
        out = []
        for fn in list(self.handlers.get(name, [])):
            out.append(fn(*args))
        return out

bus = Bus()
log = []

# late binding: every closure sees the final i
late = []
for i in range(4):
    late.append(lambda: i)
# default capture inside a def (not a comprehension)
early = []
for i in range(4):
    def f(i=i):
        return i * 10
    early.append(f)
# closure factory captures per call
def make(i):
    return lambda: i * 100
fact = [make(i) for i in range(4)]
print([f() for f in late], [f() for f in early], [f() for f in fact])

def counter(name):
    n = 0
    def inc(by):
        nonlocal n
        n += by
        log.append(name + "=" + str(n))
        return n
    return inc
clicks = counter("clicks")
keys = counter("keys")
bus.on("click", clicks)
bus.on("key", keys)
bus.on("click", lambda by: by * 2)

def once(bus, name):
    def deco(fn):
        def wrapper(*args):
            bus.off(name, wrapper)
            return fn(*args)
        bus.on(name, wrapper)
        return wrapper
    return deco

@once(bus, "click")
def first_click(by):
    log.append("first " + str(by))
    return "first"

calls = {}
def counted(fn):
    calls[fn.__name__] = 0
    def w(*a):
        calls[fn.__name__] += 1
        return fn(*a)
    return w

@counted
def layout(widgets, width):
    x = 0
    y = 0
    rows = []
    row = []
    for w in widgets:
        if x + w[1] > width and row:
            rows.append(row)
            row = []
            x = 0
            y += 1
        row.append([w[0], x, y])
        x += w[1]
    if row:
        rows.append(row)
    return rows

print(bus.emit("click", 1), bus.emit("click", 2), bus.emit("key", 5), bus.emit("nothing"))
widgets = [["btn" + str(i), 3 + (i * 7) % 5] for i in range(12)]
for width in (8, 12, 20):
    rows = layout(widgets, width)
    print(width, len(rows), [len(r) for r in rows], rows[-1][-1])
print(log, calls, bus.fired)

def state_machine():
    state = "idle"
    trans = {
        ("idle", "press"): "armed",
        ("armed", "release"): "fire",
        ("armed", "cancel"): "idle",
        ("fire", "tick"): "cooldown",
        ("cooldown", "tick"): "idle",
    }
    hist = []
    def step(ev):
        nonlocal state
        key = state + ":" + ev
        nxt = None
        for k in trans:
            if k[0] + ":" + k[1] == key:
                nxt = trans[k]
        if nxt is not None:
            hist.append(state + "->" + nxt)
            state = nxt
        return state
    return step, hist
step, hist = state_machine()
for ev in ["press", "release", "tick", "tick", "press", "cancel", "tick", "press", "release"]:
    step(ev)
print(hist, step("tick"))

ops = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "max": max, "min": min}
prog = [["+", 3, 4], ["*", 6, 7], ["-", 1, 10], ["max", 3, 9], ["min", -2, 5]]
print([ops[p[0]](p[1], p[2]) for p in prog], sorted(ops))

def compose(*fns):
    def run(x):
        for f in reversed(fns):
            x = f(x)
        return x
    return run
pipeline = compose(lambda x: x + 1, lambda x: x * 3, abs)
print([pipeline(v) for v in range(-3, 4)])

def memo_fib():
    cache = {}
    def fib(n):
        if n in cache:
            return cache[n]
        r = n if n < 2 else fib(n - 1) + fib(n - 2)
        cache[n] = r
        return r
    return fib, cache
fib, cache = memo_fib()
print(fib(80), len(cache))
