# J40 step 8f: objects a loop carries from one round to the next stay virtual (their fields in the area), taken
# from the real objects at the loop's entry. Made real, one that was not built again is the very object the loop
# started with; a store into that object through another name is seen. Expected values from CPython.


class V:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def __add__(self, o):
        return V(self.x + o.x, self.y + o.y)

    def __mul__(self, k):
        return V(self.x * k, self.y * k)

    def step(self, d):
        return self + d * 0.5


def show(v):
    return "(%.4f, %.4f)" % (v.x, v.y)


def out(name, *ts):
    print(name, " | ".join([" ".join([str(x) for x in t]) for t in ts]))


# the plain case: two objects carried, one rebuilt on one side of an `if` only
def bounce(n):
    p = V(0.0, 1.0)
    v = V(0.5, 0.0)
    g = V(0.0, -0.01)
    e = 0.0
    for i in range(n):
        v = v + g
        p = p + v * 0.1
        if p.y < 0.0:
            v = V(v.x, -v.y * 0.9)
        e += v.x * v.x + v.y * v.y
    return show(p), show(v), "%.6f" % e


out("bounce", bounce(3000))


# leaving before the object is rebuilt: the same object comes out
def same(n, stop):
    start = V(1.0, 2.0)
    p = start
    d = V(0.25, 0.5)
    for i in range(n):
        if i == stop:
            break
        p = p + d
    return p is start, show(p)


out("same", same(0, 5), same(100, 0), same(100, 7), same(3000, 2000))


# two names for one object at the entry, both carried
def alias(n):
    a = V(1.0, 1.0)
    b = a
    d = V(0.5, 0.25)
    for i in range(n):
        a = a + d
        b = b + d * 2.0
    return show(a), show(b), a is b


out("alias", alias(3000))


# a store through another name into the object a carried one still is
def store(n):
    p = V(0.0, 0.0)
    w = p
    d = V(1.0, 1.0)
    s = 0.0
    for i in range(n):
        if i % 3 == 0:
            w = p
        w.x = w.x + 0.5
        s += p.x
        if i % 5 == 0:
            p = p + d
    return show(p), "%.3f" % s


out("store", store(3000))


# the same at every entry: w is the object p is taken from, written before p is rebuilt
def store2(n, k):
    p = V(k * 1.0, 0.0)
    w = p
    d = V(1.0, 1.0)
    s = 0.0
    for i in range(n):
        w.x = w.x + 0.5
        s += p.x
        p = p + d
    return show(p), show(w), "%.3f" % s


r = None
for k in range(200):
    r = store2(40, k)
out("store2", r)


# p rebuilt on some rounds only, so the compiled code is entered while it is still the object the list holds
def store3(n, k):
    p = V(k * 1.0, 0.0)
    holder = [p]
    d = V(1.0, 1.0)
    s = 0.0
    for i in range(n):
        h = holder[0]
        h.x = h.x + 0.5
        s += p.x
        if i % 7 == 6:
            p = p + d
    return show(p), show(holder[0]), "%.3f" % s


r = None
for k in range(200):
    r = store3(40, k)
out("store3", r)


# a store into the carried object itself
def own(n):
    p = V(0.0, 0.0)
    d = V(1.0, 2.0)
    s = 0.0
    for i in range(n):
        if i % 4 == 0:
            p.y = p.y - 1.0
        p = p + d
        s += p.y
    return show(p), "%.3f" % s


out("own", own(3000))


# the field types change half way (ints): out to the interpreter and in again
def types(n):
    p = V(0.0, 0.0)
    for i in range(n):
        if i == n // 2:
            p = V(1, 2)
        if i == n // 2 + 100:
            p = V(p.x * 1.0, p.y * 1.0)
        p = p + V(1, 1) if i % 7 == 0 else p + V(0.5, 0.25)
    return show(p), type(p.x).__name__


out("types", types(3000))


# an inner loop entered again and again, lists made around it (collections)
def inner(n):
    keep = []
    q = V(0.0, 0.0)
    for k in range(n):
        p = q
        d = V(k * 0.01, 1.0)
        for i in range(50):
            p = p.step(d)
        keep.append([p, k])
        if len(keep) > 20:
            keep.pop(0)
        q = V(p.x * 0.5, p.y * 0.5)
    return show(q), len(keep), show(keep[0][0])


out("inner", inner(400))


# a while loop
def wloop(limit):
    p = V(0.0, 0.0)
    d = V(0.75, 0.5)
    n = 0
    while p.x < limit:
        p = p + d
        n += 1
    return n, show(p)


out("while", wloop(5000.0))


# an object the loop only reads (g): taken once at the entry, read from the area
def reads(n):
    p = V(0.0, 0.0)
    g = V(0.25, -0.5)
    for i in range(n):
        p = p + g
    return show(p), show(g)


out("reads", reads(3000))


# ... written through another name in the loop, handed to a call, compared by identity
def poke(o, k):
    o.y = o.y + k
    return o


def reads2(n):
    p = V(0.0, 0.0)
    g = V(1.0, 2.0)
    names = [g]
    same_count = 0
    for i in range(n):
        if i % 100 == 50:
            names[0].x = names[0].x + 1.0
        if i % 250 == 0:
            same_count += poke(g, 0.5) is g
        p = p + g
    return show(p), show(g), same_count


out("reads2", reads2(3000))


# ... with int fields, then written directly
def reads3(n):
    p = V(0, 0)
    g = V(2, 3)
    t = 0
    for i in range(n):
        p = p + g
        t += g.x * g.y
        if i == n - 500:
            g.x = 7
    return show(p), t, type(p.x).__name__


out("reads3", reads3(3000))


# ... carried, and written through a list now and then (out before the store, then taken again)
def reads4(n):
    p = V(0.0, 0.0)
    g = V(1.0, 2.0)
    names = [g]
    for i in range(n):
        if i % 100 == 50:
            names[0].x = names[0].x + 1.0
        p = p + g
    return show(p), show(g)


out("reads4", reads4(3000))
