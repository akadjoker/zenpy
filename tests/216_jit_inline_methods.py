# J40 step 8b: small methods (operators and plain methods: fields, arithmetic, compares, plain constructors) run
# inline in the caller's compiled code. Each case leaves such a method in the middle, or changes what it was
# compiled for.


class V:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def __add__(self, o):
        return V(self.x + o.x, self.y + o.y)

    def __sub__(self, o):
        return V(self.x - o.x, self.y - o.y)

    def __mul__(self, k):
        return V(self.x * k, self.y * k)

    def __truediv__(self, k):
        return V(self.x / k, self.y / k)

    def dot(self, o):
        return self.x * o.x + self.y * o.y

    def bigger(self, o):
        if self.x * self.x + self.y * self.y > o.x * o.x + o.y * o.y:
            return self
        return o

    def clamp_x(self, lo, hi):
        if self.x < lo:
            self.x = lo
        elif self.x > hi:
            self.x = hi

    def tag(self, s):
        self.name = s


class W:
    # the same method names, another class: the inline code's class check fails, the general call runs
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def __add__(self, o):
        return W(self.x + o.x * 2, self.y + o.y * 2)

    def dot(self, o):
        return self.x * o.x - self.y * o.y


def sums(n):
    acc = V(0.0, 0.0)
    d = 0.0
    for i in range(n):
        v = V(i * 0.5, 1.0)
        acc = acc + v * 0.25 - V(0.125, 0.0)
        d = d + v.dot(acc) * 0.001
    return acc.x, acc.y, d


def two_classes(n):
    # the receiver's class changes every few rounds at the same call sites
    t = 0.0
    a = V(1.0, 2.0)
    b = W(1.0, 2.0)
    for i in range(n):
        p = a if i % 5 else b
        q = p + p
        t = t + q.dot(p) + p.dot(q)
    return t


def divide(n):
    # the inline __truediv__ divides by zero at one round: ZeroDivisionError from inside it, caught here
    caught = 0
    s = 0.0
    for i in range(n):
        k = (i % 97) * 0.5
        try:
            s = s + (V(3.0, 4.0) / k).x
        except ZeroDivisionError:
            caught += 1
    return caught, s


def other_types(n):
    # dot with an argument that has no y at one round: AttributeError from inside the inline method
    s = 0.0
    errs = 0
    a = V(1.5, 2.5)
    for i in range(n):
        o = V(i * 1.0, 2.0) if i % 50 else Half(i * 1.0)
        try:
            s = s + a.dot(o)
        except AttributeError:
            errs += 1
    return s, errs


class Half:
    def __init__(self, x):
        self.x = x


def int_then_float(n):
    # the fields hold ints for a while, then floats: the inline arithmetic follows
    t = V(0, 0)
    for i in range(n):
        if i < n // 2:
            v = V(i, 2)
        else:
            v = V(i * 0.5, 2.5)
        t = t + v
    return t.x, t.y


def branches(n):
    big = V(0.0, 0.0)
    c = V(0.0, 0.0)
    for i in range(n):
        v = V((i * 7) % 13 - 6.0, (i * 3) % 11 - 5.0)
        big = big.bigger(v)
        v.clamp_x(-2.0, 2.0)
        c = c + v
    return big.x, big.y, c.x, c.y


def strings(n):
    out = []
    for i in range(n):
        v = V(i, i)
        s = "v" + str(i % 4)
        v.tag(s)
        s += "?"
        if i % 400 == 0:
            out.append(v.name + s)
    return out


def garbage(n):
    # many temporaries made inside inline methods: collections run in the middle
    acc = V(0.0, 0.0)
    keep = []
    for i in range(n):
        acc = acc + (V(1.0, 0.5) - V(0.5, 0.25)) * 0.5
        if i % 4000 == 0:
            keep.append(acc)
    return acc.x, acc.y, len(keep), keep[2].x


r = sums(3000)
print(r[0], r[1], r[2])
print(two_classes(2000))
r = divide(1000)
print(r[0], r[1])
r = other_types(1000)
print(r[0], r[1])
r = int_then_float(2000)
print(r[0], r[1])
r = branches(1500)
print(r[0], r[1], r[2], r[3])
print(strings(1600))
r = garbage(20000)
print(r[0], r[1], r[2], r[3])
