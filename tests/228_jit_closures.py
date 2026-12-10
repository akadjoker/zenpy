# Functions that make closures, compiled whole: OP_CLOSURE captures registers of the compiled frame, OP_CLOSE and
# the compiled return close them (each closure keeps its own value once the maker is gone), and the maker sees
# what its closures write to its registers during a call


class P:
    def __init__(self, x, y):
        self.x = x
        self.y = y


def make_adder(n):
    # returned closure: its upvalue must be closed when the compiled function returns (the next call reuses the
    # same stack slots)
    k = n * 2

    def add(x):
        return x + k
    return add


def make_none(n):
    # the same, returning through RETURNNIL: the closure goes out through a list
    k = n + 1
    out.append(lambda: k)


out = []


def adders(m):
    fs = []
    for i in range(m):
        fs.append(make_adder(i))
    t = 0
    for f in fs:
        t += f(1)
    return t


def nones(m):
    while out:
        out.pop()
    for i in range(m):
        make_none(i)
    t = 0
    for f in out:
        t += f()
    return t


def hot_locals(m):
    # an int and a float of this frame, changed by the closure between the loop's own reads
    a = 0
    b = 0.5

    def bump(x):
        nonlocal a, b
        a += x
        b = b * 0.5 + x

    t = 0.0
    for i in range(m):
        t += a + b
        bump(i)
        t += a - b
    return [a, b, t]


def hot_many(m):
    # hot_locals called many times: compiled whole, called from compiled code
    t = 0.0
    for i in range(m):
        r = hot_locals(5)
        t += r[2]
    return t


def outer(n):
    # a closure that makes a closure of an upvalue it holds itself (not a register of its own frame)
    base = n

    def mid(x):
        def inner(y):
            return base * 100 + x * 10 + y
        return inner
    t = 0
    for i in range(20):
        t += mid(i % 3)(i % 5)
    return t


def outers(m):
    t = 0
    for i in range(m):
        t += outer(i)
    return t


def obj_captured(m):
    # an instance in a register the closure reads (never a virtual object then)
    p = P(1, 2)

    def get():
        return p.x * 10 + p.y

    t = 0
    for i in range(m):
        p.x = i
        t += get()
        p = P(i, i + 1)
        t += get()
    return t


def str_captured(m):
    s = "a"

    def grow(c):
        nonlocal s
        s += c

    for i in range(m):
        grow("b")
        s += "c"
    t = s
    grow("d")
    return [len(s), t[-3:], s[-3:]]


def raiser(n, keep):
    v = n * 3

    def get():
        return v
    keep.append(get)
    if n % 2:
        raise ValueError("odd")
    v += 1
    return v


def raisers(m):
    keep = []
    t = 0
    for i in range(m):
        try:
            t += raiser(i, keep)
        except ValueError:
            t += 1000
    for g in keep:
        t += g()
    return t


def counters(m):
    # each maker's own cell: n closures, each with its count
    def maker(start):
        c = start

        def step():
            nonlocal c
            c += 1
            return c
        return step
    cs = []
    for i in range(m):
        cs.append(maker(i * 10))
    t = 0
    for r in range(3):
        for s in cs:
            t += s()
    return t


print(adders(3000))
print(nones(3000))
print(hot_locals(2000))
print(hot_many(2000))
print(outers(300))
print(obj_captured(2000))
print(str_captured(500))
print(raisers(2000))
print(counters(2000))
