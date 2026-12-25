# `return a, b` in a generator gives the tuple (it gave the first value only), and a keyword after **mapping that repeats a name is an error.
def gen(e):
    if e: return 1, 2, 3
    got = yield 0
    try: return got, "x"
    finally: got = None
def last(g, *send):
    try:
        next(g)
        for v in send: g.send(v)
    except StopIteration as stop: return stop.value
print(last(gen(True)), last(gen(False), 7), last(gen(False), "a", "b"))
def outer(e):
    r = yield from gen(e)
    yield r
    return r, [r]
print(list(outer(True)), last(outer(True), None))
def many():
    yield 1
    return 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
print(last(many(), None))
def f(*a, **k): return len(a), sorted(k.items())
def h(a, b=2, **k): return a, b, sorted(k.items())
for t in (lambda: f(**{"a": 1}, a=2), lambda: f(**{"a": 1}, b=2, **{"c": 3}), lambda: f(b=0, **{"a": 1}, c=[3], d=f(**{"z": 1}, y=2)), lambda: f(**{"a": 1}, b=2, **{"b": 3}),
          lambda: h(1, **{"c": 1}, b=5), lambda: h(1, **{"b": 1}, b=5), lambda: h(**{"a": 1}, a=5), lambda: dict(**{"a": 1}, b=2), lambda: h(1, **{}, c=1, d=2)):
    try: print(t())
    except TypeError: print("TypeError")
# The values change places: they need registers of their own, inside the generator's stack.
def swap(a, b):
    yield a
    return b, a
def rot(a, b, c, d, e, f, g, h):
    yield
    return h, a, b, c, d, e, f, g
def same(a):
    yield
    return a, a, a, a, a, a
def closed(a, b):
    k = lambda: (a, b)
    yield
    return b, a, k
def run(g):
    while True:
        try: next(g)
        except StopIteration as stop: return stop.value
live = [swap(i, str(i)) for i in range(200)]
for g in live: next(g)
print([run(g) for g in live][::50], run(rot(*range(8))), run(same("s")), run(closed(1, 2))[2]())
def plain(a, b, c): return c, a, b
def deep(n): return plain(n, 1, 2) if n == 0 else deep(n - 1)
print(plain(1, 2, 3), deep(900), (lambda a: (a, a, a))(1), plain(*plain(*plain(1, 2, 3))))
