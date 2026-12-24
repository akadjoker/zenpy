import copy

import sys
PY = hasattr(sys, "getrefcount")


def clean():
    if PY:
        __import__("gc").collect()
    else:
        collect()


def show(name, f):
    try:
        print(name, f())
    except Exception as e:
        print(name, type(e).__name__, e)


# ---- __init__ is not called
class Point:
    kind = "point"
    shared = [1]

    def __init__(self, x, y):
        print("init", x, y)
        self.x = x
        self.y = y


p = Point([1], {"k": [2]})
p.note = "added"
p.me = p
q = copy.copy(p)
d = copy.deepcopy(p)
print(q.x is p.x, q.y is p.y, q.note, q.me is p, q is p, type(q) is Point)
print(d.x, d.x is p.x, d.y, d.y["k"] is p.y["k"], d.note, d.me is d, d.shared is Point.shared, d.kind)
p.shared = [2]
print(copy.deepcopy(p).shared, copy.deepcopy(p).shared is p.shared, copy.copy(p).shared is p.shared)
r = Point(1, 2)
del r.y
print(hasattr(copy.copy(r), "y"), hasattr(copy.deepcopy(r), "y"), copy.deepcopy(r).x)


class Empty:
    pass


print(type(copy.copy(Empty())) is Empty, type(copy.deepcopy(Empty())) is Empty)


class Base:
    def __init__(self):
        self.a = [1]


class Child(Base):
    def __init__(self):
        super().__init__()
        self.b = self.a


c = copy.deepcopy(Child())
print(c.a is c.b, c.a, type(c) is Child)

# ---- one object by two names, cycles through everything
one = [1]
both = {"a": one, "b": [one, one], "t": {"u": one}}
twin = copy.deepcopy(both)
twin["a"].append(2)
print(twin, both)
loop = {"l": []}
loop["l"].append(loop)
o = Empty()
o.loop = loop
loop["o"] = o
k = copy.deepcopy(o)
print(k.loop["l"][0] is k.loop, k.loop["o"] is k, k.loop is loop)
key = Empty()
key.name = "key"
m = copy.deepcopy([{key: key}, key])
print(m[0][m[1]] is m[1], list(m[0])[0] is m[1], m[1] is key)
s = copy.deepcopy([set([key, 1, "a"]), key])
print(s[1] in s[0], key in s[0], len(s[0]), 1 in s[0], "a" in s[0])


# ---- keys by value
class Key:
    def __init__(self, n):
        self.n = n

    def __hash__(self):
        clean()
        return hash(self.n)

    def __eq__(self, other):
        clean()
        return isinstance(other, Key) and self.n == other.n


table = {Key(1): [1], Key(2): [2], (1, 2): "pair"}
t = copy.deepcopy(table)
print(t[Key(1)], t[Key(2)] is table[Key(2)], t[(1, 2)], len(t), len(copy.copy(table)))
print(Key(5) in copy.deepcopy(set([Key(5), Key(6)])), len(copy.copy(set([Key(5), Key(6)]))))


# ---- the hooks: they collect, make garbage, copy inside, and change what is being copied
class Hooked:
    def __init__(self, name, data):
        self.name = name
        self.data = data

    def __copy__(self):
        return "copy of " + self.name

    def __deepcopy__(self, memo):
        junk = [[i] for i in range(200)]
        clean()
        new = Hooked(self.name + "'", copy.deepcopy(self.data, memo))
        clean()
        return new


common = ["common"]
h = Hooked("h", [common, {"c": common}])
tree = [h, common, h, [h.data, [Hooked("i", h)]]]
t = copy.deepcopy(tree)
print(copy.copy(h), t[0].name, t[0] is t[2], t[0].data[0] is t[1], t[3][0] is t[0].data, t[3][1][0].data is t[0], t[1] is common)
deep = common
for i in range(30):
    deep = Hooked(str(i), [deep, common])
t = copy.deepcopy(deep)
n = 0
while isinstance(t, Hooked):
    last = t.data
    t = t.data[0]
    n += 1
print(n, last[0] is last[1], t)


class Same:
    def __deepcopy__(self, memo):
        return self


same = Same()
print(copy.deepcopy([same, same])[1] is same, copy.deepcopy(same) is same)


class Cutter:
    def __init__(self, act):
        self.act = act

    def __deepcopy__(self, memo):
        self.act()
        clean()
        return "cut"


work = [1, [2], Cutter(lambda: work.clear()), [3], [4]]
print(copy.deepcopy(work), work)
work = [1, Cutter(lambda: work.append("late")), [3]]
print(copy.deepcopy(work))
work = {"a": Cutter(lambda: work.pop("b")), "b": 2}
show("dict shrinks", lambda: copy.deepcopy(work))
work = {"a": Cutter(lambda: work.update({"z": 1})), "b": 2}
show("dict grows", lambda: copy.deepcopy(work))
work = Empty()
work.a = Cutter(lambda: setattr(work, "b", [5]))
work.b = [6]
print(copy.deepcopy(work).a)


class Raises:
    def __deepcopy__(self, memo):
        raise ValueError("cannot")

    def __copy__(self):
        raise ValueError("cannot copy")


keep = [[1], [2]]
show("raises", lambda: copy.deepcopy([keep, {"r": Raises()}, keep]))
show("raises", lambda: copy.copy(Raises()))
print(keep)


# ---- __reduce__, __getstate__, __setstate__
class Pair:
    def __init__(self, a, b=0):
        print("pair", a, b)
        self.a = a
        self.b = b

    def __reduce__(self):
        return (Pair, (self.a, self.b))


a = [1]
t = copy.deepcopy([Pair(a, a), a])
print(t[0].a is t[0].b, t[0].a is t[1], t[0].a is a)
print(copy.copy(Pair(a, 2)).a is a)


class Bag:
    def __init__(self, *items):
        self.items = list(items)
        self.extra = {}

    def append(self, x):
        clean()
        self.items.append(x)

    def __setitem__(self, k, v):
        clean()
        self.extra[k] = v

    def __reduce__(self):
        return (Bag, (), {"seen": a}, iter(self.items), iter(list(self.extra.items())))


b = Bag(a, 5, a)
b["x"] = a
b["y"] = [b]
t = copy.deepcopy([a, b])
print(t[1].items[0] is t[0], t[1].items[2] is t[0], t[1].seen is t[0], t[1].extra["x"] is t[0], t[1].extra["y"][0] is t[1], t[1].items)
t = copy.copy(b)
print(t.items[0] is a, t.seen is a, t.extra["y"][0] is b)


class Whole:
    def __reduce__(self):
        return "Whole"


w = Whole()
print(copy.copy(w) is w, copy.deepcopy([w])[0] is w)


class State:
    def __init__(self, n):
        self.n = n
        self.cache = "big"

    def __getstate__(self):
        return {"n": self.n}


s = copy.deepcopy(State([1]))
print(s.n, hasattr(s, "cache"), copy.copy(State(3)).n, hasattr(copy.copy(State(3)), "cache"))


class Restored(State):
    def __setstate__(self, state):
        clean()
        self.n = state["n"]
        self.cache = "made again"


r = Restored(a)
r.cache = None
print(copy.deepcopy(r).cache, copy.copy(r).n is a, copy.deepcopy([r, a])[0].n is a)


class OnlySet:
    def __init__(self):
        self.x = [1]

    def __setstate__(self, state):
        self.got = sorted(state.keys())
        self.x = state["x"]


print(copy.deepcopy(OnlySet()).got, copy.copy(OnlySet()).got)


# ---- methods, functions, classes, exceptions
class Button:
    def __init__(self):
        self.on = self.press
        self.count = [0]

    def press(self):
        self.count[0] += 1


u = Button()
v = copy.deepcopy(u)
v.on()
v.on()
print(u.count, v.count, copy.copy(v).count is v.count)
print(copy.deepcopy(clean) is clean, copy.deepcopy(Button) is Button, copy.deepcopy([len, str, None, 1.5, "x"])[0] is len, copy.copy(range(3)))
e = copy.deepcopy(ValueError("bad", [1]))
print(type(e).__name__, e.args[1], str(copy.copy(KeyError("k"))))
try:
    raise ValueError("raised")
except ValueError as x:
    err = x
print(str(copy.deepcopy(err)), copy.copy(err).args[0])


def gen():
    yield 1


show("generator", lambda: copy.copy(gen()))
show("generator", lambda: copy.deepcopy([keep, gen()]))
show("module", lambda: copy.deepcopy(copy))
show("module", lambda: copy.copy(copy))
show("copy()", lambda: copy.copy())
show("copy(1, 2)", lambda: copy.copy(1, 2))
show("deepcopy()", lambda: copy.deepcopy())
show("deepcopy(four)", lambda: copy.deepcopy(1, 2, 3, 4))
show("keyword", lambda: copy.deepcopy([], y=1))
show("memo", lambda: copy.deepcopy([], 5))
print(copy.Error is copy.error, issubclass(copy.Error, Exception), copy.deepcopy(x=[1], memo=None), copy.deepcopy([1], {}))
memo = {}
first = copy.deepcopy(a, memo)
print(copy.deepcopy([a, a], memo)[1] is first, copy.deepcopy(a) is first)

# ---- many objects, with the collector at work
rows = [{"id": i, "tags": ["t" + str(i % 7)], "next": None} for i in range(3000)]
for i in range(3000):
    rows[i]["next"] = rows[i - i % 50 + (i + 1) % 50]
new = copy.deepcopy([rows, rows[5]])
clean()
print(new[0][5] is new[1], new[0][49]["next"] is new[0][0], new[0][10]["next"] is new[0][11], new[0][2998]["tags"], len(new[0]))
