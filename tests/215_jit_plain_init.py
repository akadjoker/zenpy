# J40 step 8a: a class whose __init__ only copies its arguments into fields is built by the compiled code with no
# frame (the instance made, the fields written). Each case changes something that code compared at compile time.


class P:
    def __init__(self, x, y):
        self.x = x
        self.y = y


class Q:
    def __init__(self, a, b):
        # the other order, and one argument twice
        self.b = b
        self.a = a
        self.c = a


def plain(n):
    t = 0.0
    for i in range(n):
        p = P(i * 0.5, i)
        t = t + p.x + p.y
    return t


def swap_global(n):
    # the global P becomes another class halfway: the next call is the general one
    global P
    old = P
    t = 0
    for i in range(n):
        if i == n // 2:
            P = Q
        p = P(i, 2 * i)
        t = t + (p.x + p.y if i < n // 2 else p.a + p.b * 3 + p.c)
    P = old
    return t


class D:
    speed = 5.0
    name = "d"

    def __init__(self, x):
        self.x = x


def defaults(n):
    # the fields __init__ leaves alone keep the class body's values
    t = 0.0
    for i in range(n):
        d = D(i)
        t = t + d.x + d.speed
        if i == 7:
            print(d.name, d.speed, d.x)
    return t


class Base:
    def __init__(self, x, y):
        self.x = x
        self.y = y


class Child(Base):
    def area(self):
        return self.x * self.y


def inherited(n):
    t = 0
    for i in range(n):
        c = Child(i, 3)
        t = t + c.area()
    return t


class Tag:
    def __init__(self, label):
        self.label = label


def strings(n):
    # a string argument kept in a field, then grown from a copy: the field stays as it was
    out = []
    for i in range(n):
        s = "t" + str(i % 7)
        g = Tag(s)
        s += "!"
        if i % 300 == 0:
            out.append(g.label + "/" + s)
    return out


class V:
    def __init__(self, x, y, z):
        self.x = x
        self.y = y
        self.z = z

    def __add__(self, o):
        return V(self.x + o.x, self.y + o.y, self.z + o.z)

    def __mul__(self, k):
        return V(self.x * k, self.y * k, self.z * k)


def many(n):
    # many short-lived instances: collections run in the middle of the loop
    keep = []
    acc = V(0.0, 0.0, 0.0)
    for i in range(n):
        v = V(i * 0.25, 1.0, -0.5) * 0.5
        acc = acc + v
        if i % 2500 == 0:
            keep.append(v)
    return acc.x, acc.y, acc.z, len(keep), keep[-1].x


print(plain(1500))
print(swap_global(1200))
print(defaults(1300))
print(inherited(1400))
print(strings(1500))
r = many(20000)
print(r[0], r[1], r[2], r[3], r[4])
