# collect() inside deepcopy hooks and while a deque is iterated
import copy
from collections import deque

import sys
PY = hasattr(sys, "getrefcount")


def clean():
    if PY:
        __import__("gc").collect()
    else:
        collect()


class H:
    def __init__(self, n, data):
        self.n = n
        self.data = data

    def __deepcopy__(self, memo):
        junk = [[i, str(i)] for i in range(50)]
        clean()
        new = H(self.n, copy.deepcopy(self.data, memo))
        clean()
        return new


class R:
    def __init__(self, a):
        self.a = a

    def __reduce__(self):
        clean()
        return (R, ([str(self.a)],), {"s": ["st" + str(self.a)]})


class S:
    def __init__(self, a):
        self.a = a

    def __getstate__(self):
        clean()
        return {"a": ["v" + str(self.a)]}

    def __setstate__(self, st):
        clean()
        self.a = st["a"]
        clean()


class K:
    def __init__(self, n):
        self.n = n

    def __hash__(self):
        clean()
        return self.n

    def __eq__(self, o):
        clean()
        return isinstance(o, K) and o.n == self.n


deep = ["end" + str(1)]
for i in range(200):
    deep = H("h" + str(i), [deep, {"k" + str(i): [i]}])
c = copy.deepcopy(deep)
n = 0
while isinstance(c, H):
    assert c.n == "h" + str(199 - n)
    assert c.data[1] == {"k" + str(199 - n): [199 - n]}
    c = c.data[0]
    n += 1
print("hooks", n, c)
src = [[R(i), S(i), {K(i): ["x" + str(i)]}, set([K(i), K(i + 1)]), deque([H(i, ["d" + str(i)])], 3)] for i in range(60)]
out = copy.deepcopy(src)
clean()
ok = True
for i in range(60):
    r, s, d, t, q = out[i]
    if r.a != [str(i)] or r.s != ["st" + str(i)] or s.a != ["v" + str(i)] or d[K(i)] != ["x" + str(i)] or len(t) != 2 or q[0].data != ["d" + str(i)] or q.maxlen != 3:
        ok = False
print("kinds", ok)


class E:
    def __init__(self, n):
        self.n = [n]

    def __eq__(self, o):
        clean()
        return self.n == o.n

    def __repr__(self):
        clean()
        return "E" + str(self.n[0])


d = deque()
for i in range(100):
    d.append(E(i))
total = 0
for x in d:
    junk = [str(i) for i in range(20)]
    clean()
    total += x.n[0]
print("for", total)
total = 0
for x in deque([E(i) for i in range(50)]):
    clean()
    total += x.n[0]
print("temporary", total)
for x in reversed(deque([E(i) for i in range(5)])):
    clean()
    total += x.n[0]
print("reversed", total, E(50) in d, d.index(E(77)), d.count(E(3)), d == copy.copy(d), repr(d)[:20])


def gen():
    for i in range(40):
        clean()
        yield ["g" + str(i)]


e = deque(gen(), 30)
e.extend(gen())
e.extendleft(gen())
clean()
print("extend", len(e), e[0], e[29])


class Evil:
    def __eq__(self, o):
        d.clear()
        clean()
        return False


d.appendleft(Evil())
try:
    print(E(5) in d)
except Exception as x:
    print(type(x).__name__, x)
d = deque([E(i) for i in range(10)])
try:
    for x in d:
        d.popleft()
        clean()
except Exception as x:
    print(type(x).__name__, x)
print("done", len(d))
