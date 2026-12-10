# Closures in compiled code: GETUPVAL / SETUPVAL read and write the running closure's upvalues (open: a register
# of the frame that made it; closed: the upvalue's own value), and the caller sees what the closure wrote


class P:
    def __init__(self, x, y):
        self.x = x
        self.y = y


def counter():
    # closed upvalue: the maker has returned
    n = 0

    def inc(d):
        nonlocal n
        n += d
        return n
    return inc


def open_int_then_float(m):
    # open upvalue: the caller's register, changed by the closure from int to float half way
    k = 1
    t = 0

    def bump(x):
        nonlocal k
        if x == m // 2:
            k = 0.5
        return x * k
    for i in range(m):
        t += bump(i)
    return [t, k]


def caller_reads(m):
    # the closure writes the caller's local; the caller's compiled loop reads it after each call
    acc = 0
    s = 0

    def add(x):
        nonlocal acc
        acc += x
    for i in range(m):
        add(i)
        s += acc
    return s


def strings(m):
    # a string kept in an upvalue and in the caller: the closure's += must not change the caller's copy
    s = "a"

    def grow():
        nonlocal s
        s += "b"
        return s
    keep = []
    for i in range(m):
        keep.append(s)
        grow()
    return [len(s), keep[0], keep[3], s[-3:]]


def string_alias(m):
    # the caller keeps the string in a plain local: the closure's += on what GETUPVAL read must make a new string
    s = "x"

    def grow():
        nonlocal s
        s += "y"
    out = 0
    for i in range(m):
        before = s
        grow()
        out += len(before)
    return [out, len(s)]


def string_stored(m):
    # a new string stored in the upvalue (SETUPVAL), then grown in the closure's own register: the upvalue keeps
    # the old text
    s = ""

    def f(i):
        nonlocal s
        t = s + "y"
        s = t
        t += "z"
        return len(t)
    tot = 0
    for i in range(m):
        tot += f(i)
    return [tot, len(s), s[-2:]]


def objects(m):
    # an instance made in the closure's loop goes into the upvalue (it escapes)
    last = None

    def setp(i):
        nonlocal last
        p = P(i, i * 2)
        last = p
        return p.x + p.y
    t = 0
    for i in range(m):
        t += setp(i)
    return [t, last.x, last.y]


def nested(m):
    # two levels: the inner closure reads the outer function's and the middle one's locals
    a = 3

    def mid():
        b = 4

        def inner(x):
            nonlocal b
            b += 1
            return x * a + b
        t = 0
        for i in range(m):
            t += inner(i)
        return [t, b]
    return mid()


def none_then_int(m):
    # an upvalue that is None first, then an int
    v = None

    def get(i):
        nonlocal v
        if v is None:
            r = 0
        else:
            r = v
        if i == 10:
            v = 7
        return r
    t = 0
    for i in range(m):
        t += get(i)
    return t


def make_scale(f):
    def sc(x):
        return x * f
    return sc


def scales(m):
    # one function, two closures with other upvalues: the code reads the running closure's
    a = make_scale(2)
    b = make_scale(0.25)
    t = 0
    u = 0.0
    for i in range(m):
        t += a(i)
        u += b(i)
    return [t, u]


inc = counter()
r = 0
for i in range(1000):
    r += inc(1)
print(r, inc(0))
print(open_int_then_float(1000))
print(caller_reads(1000))
print(strings(200))
print(string_alias(300))
print(string_stored(300))
print(objects(1000))
print(nested(500))
print(none_then_int(1000))
print(scales(1000))
