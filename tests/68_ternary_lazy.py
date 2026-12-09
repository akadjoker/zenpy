# `a if c else b` evaluates `a` only when c is true (was evaluated eagerly).
z = 0.0
assert (1.0 / z if z != 0 else 5) == 5
def f(r):
    return abs(1.0 / r) if r != 0 else 1e30
assert f(0.0) == 1e30 and f(-2.0) == 0.5
log = []
def side(x):
    log.append(x)
    return x
v = side("t") if len(log) > 100 else side("f")
assert v == "f" and log == ["f"]
xs = []
r = xs[0] if xs else None
assert r is None
d = {}
assert (d["k"] if "k" in d else 0) == 0
# nested, chained comparisons, and/or, calls and comprehensions in each slot
a = 3
assert ("big" if a > 10 else "mid" if a > 2 else "small") == "mid"
assert ([i * i for i in range(a)] if 1 < a < 5 else []) == [0, 1, 4]
assert (side(1) and side(2) if a == 4 else side(9)) == 9
assert (len(log) if log and log[-1] == 9 else -1) == 2
# the true branch sits on the hot path inside loops
acc = 0
for x in range(-3, 4):
    acc += 100 // x if x != 0 else 1000
assert acc == 100 // -3 + 100 // -2 + 100 // -1 + 1000 + 100 + 50 + 33
class P:
    def __init__(self, v):
        self.v = v
ps = [P(1), None, P(3)]
assert [p.v if p is not None else 0 for p in ps] == [1, 0, 3]
t = (lambda q: q[0] if q else "e")
assert t([]) == "e" and t(["x"]) == "x"
print("ok")
