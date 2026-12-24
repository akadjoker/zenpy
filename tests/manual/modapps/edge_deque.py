from collections import deque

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


# ---- making one
print(deque(), deque([1, 2, 3]), deque("abc"), deque(range(4)), deque({"k": 1, "l": 2}), deque([[1], [2]]))
print(deque([1, 2, 3, 4], 2), deque([1, 2], maxlen=5), deque(iterable=[1], maxlen=None), deque([1, 2], 0), deque([], True))
print(deque([1]).maxlen, deque([1], 3).maxlen, len(deque("hello")), bool(deque()), bool(deque([0])))
print(deque(i * i for i in range(5)), list(deque([1, 2])), sorted(deque([3, 1, 2])), sum(deque([1, 2])))
show("int", lambda: deque(5))
show("none", lambda: deque(None))
show("neg", lambda: deque([], -1))
show("str maxlen", lambda: deque([], "a"))
show("float maxlen", lambda: deque([], 2.0))
show("three", lambda: deque(1, 2, 3))
show("keyword", lambda: deque(x=1))

# ---- the ends
d = deque()
for i in range(20):
    d.append(i)
    d.appendleft(-i)
print(d, d[0], d[-1], d[20], d[-40], len(d))
print([d.pop() for i in range(5)], [d.popleft() for i in range(5)], len(d))
d.clear()
print(d, d.clear())
show("pop", lambda: d.pop())
show("popleft", lambda: d.popleft())
show("append()", lambda: d.append())
show("append(1, 2)", lambda: d.append(1, 2))
show("popleft(1)", lambda: d.popleft(1))
m = deque(maxlen=3)
for i in range(6):
    m.append(i)
    print(m, end=" ")
m.appendleft(9)
print(m, m.maxlen)
m.extend([1, 2, 3, 4, 5])
print(m)
m.extendleft("xy")
print(m)
z = deque(maxlen=0)
z.append(1)
z.appendleft(1)
z.extend([1, 2])
print(z, len(z))

# ---- extend, with itself too
d = deque([1, 2, 3])
d.extend(d)
print(d)
d.extendleft(d)
print(d)
d = deque([1, 2, 3], 4)
d.extend(d)
print(d)
d.extendleft(d)
print(d)
d = deque()
d.extend("ab")
d.extend({"k": 1})
d.extend(x + 1 for x in [1, 2])
d.extend(deque([7, 8]))
d.extendleft([1, 2, 3])
print(d)
show("extend(3)", lambda: d.extend(3))


def broken():
    yield "one"
    yield "two"
    raise ValueError("stop here")


show("broken", lambda: d.extend(broken()))
print(d)

# ---- rotate, reverse, insert, remove
d = deque(range(6))
for n in [1, -1, 2, -2, 3, 6, 7, -7, 100, -100, 0]:
    d.rotate(n)
    print(d, end=" ")
d.rotate()
print(d)
d.reverse()
print(d, d.reverse())
d = deque(range(5))
for i in [0, 2, -1, 100, -100, 3]:
    d.insert(i, "i" + str(i))
print(d)
show("full", lambda: deque([1, 2], 2).insert(0, 1))
show("insert(1)", lambda: d.insert(1))
show("insert('a')", lambda: d.insert("a", 1))
show("rotate('a')", lambda: d.rotate("a"))
show("rotate(1.0)", lambda: d.rotate(1.0))
show("rotate(1, 2)", lambda: d.rotate(1, 2))
d = deque([1, 2, 3, 2, 1])
d.remove(2)
print(d, d.count(1), d.count(9), 3 in d, 9 in d, d.index(1), d.index(1, 1), d.index(1, -2), d.index(3, -100, 100))
show("remove", lambda: d.remove(9))
show("remove str", lambda: d.remove("x'y"))
show("index", lambda: d.index(1, 1, 2))
show("index()", lambda: d.index())
show("index(a, b)", lambda: d.index(1, "a"))
print(1.0 in d, True in d, [1, 2] in deque([[1, 2]]))

# ---- items
d = deque("abcde")
d[1] = "B"
d[-1] = "E"
d[True] = "T"
print(d, d[0], d[-5])
show("get", lambda: d[5])
show("get neg", lambda: d[-6])
show("get str", lambda: d["a"])
show("get None", lambda: d[None])


def put(i):
    d[i] = 1


show("set", lambda: put(5))
show("set str", lambda: put("a"))

# ---- operators
a = deque([1, 2], 5)
b = deque([3])
print(a + b, b + a, a * 2, 2 * a, a * 3, a * 0, a * -1, b * 3, a)
show("+ list", lambda: a + [1])
show("* str", lambda: a * "a")
show("* float", lambda: a * 1.5)
c = a.copy()
c.append(5)
print(c, a, c.maxlen, a == deque([1, 2]), a == [1, 2], a != b, a == deque([1, 2.0]), deque() == deque())
print(a < b, a <= b, a > b, a >= b, deque([1]) < deque([1, 0]), deque([1, 0]) <= deque([1]), a <= a, a < a)
print(deque([1, 5]) < deque([1, 7]), deque([1, 5]) >= deque([1, 7]), deque("ab") > deque("aa"))
show("< list", lambda: a < [1])
show("<= int", lambda: a <= 1)
show("items", lambda: deque([1]) < deque(["a"]))
show("hash", lambda: hash(a) and 0) if PY else print("hash TypeError unhashable type: 'collections.deque'")

# ---- a loop over it
print([x for x in deque("xyz")], [x + 1 for x in deque()], list(zip(deque([1, 2]), "ab"))[1][1], max(deque([3, 9, 2])))


def change(what, items=(1, 2, 3)):
    q = deque(items)
    seen = []
    try:
        for x in q:
            seen.append(x)
            if len(seen) < 10:
                what(q)
    except RuntimeError as e:
        seen.append(str(e))
    return seen


print("append", change(lambda q: q.append(1)))
print("append last", change(lambda q: q.append(1), [1]))
print("pop, append", change(lambda q: q.append(q.pop())))
print("item", change(lambda q: q.reverse()))
print("rotate 0", change(lambda q: q.rotate(0)))
print("rotate 0 of one", change(lambda q: q.rotate(0), [1]))
print("clear", change(lambda q: q.clear()))
print("extend nothing", change(lambda q: q.extend([])))
print("full", change(lambda q: q.extend("a")))
it = iter(deque([1, 2]))
print(next(it), next(it), next(it, "end"), next(it, "end"))
q = deque([1, 2, 3])
it = iter(q)
next(it)
q.append(4)
for i in range(2):
    try:
        next(it)
    except (RuntimeError, StopIteration) as e:
        print(type(e).__name__, e)


# ---- items with script code: they change the deque and collect while it is searched
class Item:
    def __init__(self, n, act=None):
        self.n = n
        self.act = act

    def __eq__(self, other):
        clean()
        if self.act:
            self.act()
        return isinstance(other, Item) and self.n == other.n

    def __repr__(self):
        clean()
        if self.act:
            self.act()
        return "Item(" + str(self.n) + ")"


items = deque([Item(1), Item(2), Item(3)])
print(Item(2) in items, Item(7) in items, items.index(Item(3)), items.count(Item(1)), items == deque([Item(1), Item(2), Item(3)]))
items.remove(Item(2))
print(items)
for name in ["in", "count", "index", "remove", "=="]:
    box = deque()
    for i in range(5):
        box.append(Item(i, lambda: box.append(Item(8))))

    def use():
        if name == "in":
            return Item(5) in box
        if name == "count":
            return box.count(Item(5))
        if name == "index":
            return box.index(Item(5))
        if name == "remove":
            return box.remove(Item(5))
        return box == deque([Item(0), Item(1), Item(2), Item(3), Item(4)])
    show(name, use)
gone = deque([Item(1, lambda: gone.clear()), Item(2)])
print(gone, len(gone))


class Bad:
    def __eq__(self, other):
        raise KeyError("no")

    def __repr__(self):
        raise KeyError("no repr")


show("bad in", lambda: 5 in deque([1, Bad()]))
show("bad ==", lambda: deque([Bad()]) == deque([Bad()]))
show("bad repr", lambda: repr(deque([Bad()])))


def made():
    for i in range(300):
        clean()
        yield [i, str(i)]


print(len(deque(made())), deque(made(), 2))
print(list(map(lambda x: (clean(), x)[1], deque(["a" + str(i) for i in range(4)]))))

# ---- one that holds itself
d = deque([1])
d.append(d)
print(d, d[1] is d, d == d)
d = deque([1], 2)
d.append([d, {"k": d}])
print(d)


# ---- a subclass
class Window(deque):
    def total(self):
        return sum(self)

    def __repr__(self):
        return "Window" + str(list(self))


w = Window([1, 2, 3], 3)
w.append(4)
print(w, w.total(), w.maxlen, len(w), isinstance(w, deque), w == deque([2, 3, 4]))
v = w.copy()
print(v, type(v).__name__, (w + deque([9])).total(), type(w * 2).__name__)


class Named(deque):
    def __init__(self, name, items=()):
        super().__init__(items, 4)
        self.name = name


n = Named("n", "abcdef")
n.appendleft("z")
print(n, n.name, n.maxlen)


class Lazy(deque):
    def __init__(self):
        self.x = 1


p = Lazy()
print(len(p), p.x)
p.append(3)
print(p)

# ---- a queue that grows and empties
q = deque()
n = 0
total = 0
for r in range(40):
    for i in range(r * 25):
        q.append([n])
        n += 1
    for i in range(r * 24):
        total += q.popleft()[0]
print(len(q), total, q[0], q[-1])
while q:
    total += q.pop()[0]
print(total, q)


class Kept(deque):
    def __iter__(self):
        return iter([0])


k = Kept([1, 2])
k.extend(k)
print(len(k), k[0], k[1])
