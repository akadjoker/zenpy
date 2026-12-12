# The variable of a `for` is one variable: the body, a closure and the code after the loop share it.
# Expected values from CPython 3.
got = []

def h():
    seen = []
    i = 7
    for r in range(3):
        seen.append(i)
        for i in range(3):
            n = i
        i = 50 + r
    return seen, i


def w():
    seen = []
    i = 7
    k = 0
    while k < 3:
        seen.append(i)
        for i in range(2):
            step = i
        i += 10
        k += 1
    return seen, i


got.append([h()])
got.append([w()])


def closure():
    seen = []
    fs = []
    i = 7
    for r in range(3):
        seen.append(i)
        for i in range(3):
            n = i
            fs.append(lambda: i)
        i = 50 + r
    return seen, i, [f() for f in fs]


def in_try():
    i = 1
    try:
        for i in range(5):
            n = i
            if i == 3:
                i = 99
                raise ValueError("x")
    except ValueError as e:
        m = str(e)
    return i, n, m


def try_last():
    try:
        for i in range(3):
            n = i
            i = 99
    finally:
        z = 1
    return i, n, z


def apart():
    seen = []
    b = 1
    gap = 0
    a = 2
    for r in range(3):
        seen.append((a, b))
        for a, b in [(3, 4), (5, 6)]:
            n = a
            b += 1
        a = 60 + r
    return seen, a, b, gap


def genexp():
    seen = []
    i = 0
    for r in range(2):
        seen.append(i)
        for i in range(3):
            n = sum([i * q for q in [1, 2]])
        i = -r - 1
    return seen, i, n


def rebind():
    out = []
    for i in range(3):
        i *= 2
        j = i
        out.append(i)
    return out, i, j


got.append([closure()])
got.append([in_try()])
got.append([try_last()])
got.append([apart()])
got.append([genexp()])
got.append([rebind()])
for i in range(3):
    k = i
    i = i * 5
got.append([i, k])
for _, p in [(1, 2), (3, 4)]:
    k = p
got.append([k])


def a():
    fs = []
    for i in range(3):
        fs.append(lambda: i)
    i = 100
    return [f() for f in fs], i


def b():
    fs = []
    for i in range(3):
        n = i
        fs.append(lambda: i)
    i = 100
    return [f() for f in fs], i, n


def c():
    for i in range(3):
        n = i
    for i in range(5):
        m = i
    return i, n, m


def d(xs):
    for a, (b, c) in xs:
        n = a
    return a, b, c, n


def e():
    try:
        raise ValueError("x")
    except ValueError as err:
        n = str(err)
    for j in range(2):
        if j == 1:
            break
        k = j
    j += 10
    return n, j, k


def g():
    out = []
    for i in range(3):
        for k in range(2):
            z = i * k
            out.append(lambda: (i, k, z))
    return [f() for f in out], i, k, z


for f in (a, b, c, e, g):
    got.append([f()])
got.append([d([(1, (2, 3)), (4, (5, 6))])])


def show():
    return i


for i in range(3):
    i = i * 5
got.append([i])
for i in range(3):
    i += 100
    got.append([show()])
for i in [1, 2, 3]:
    i = i * 5
got.append([i])
for i in [1, 2, 3]:
    i *= 7
got.append([i, show()])
for a, b in [(1, 2), (3, 4)]:
    a = a * 10
    b += 1
got.append([a, b])
for k, v in enumerate([5, 6]):
    v, k = k, v
got.append([k, v])
for i in range(2):
    for i in range(5, 7):
        pass
got.append([i])
for i in range(3):
    while i < 10:
        i += 4
got.append([i, [i for i in range(2)]])
for i in range(2):
    if (i := i + 40) > 2:
        pass
got.append([i])


def declared():
    global gi
    for gi in range(4):
        pass
    for gi in [8, 9]:
        pass
    gi += 1


gi = 0
declared()
got.append([gi])


def mixed():
    global ga
    for ga, loc in [(1, 2), (3, 4)]:
        loc += 1
    for _, ga in zip([1], [ga * 2]):
        pass
    return loc


ga = 0
got.append([mixed(), ga])

expected = [
    [([7, 50, 51], 52)],
    [([7, 11, 11], 11)],
    [([7, 50, 51], 52, [52, 52, 52, 52, 52, 52, 52, 52, 52])],
    [(99, 3, 'x')],
    [(99, 2, 1)],
    [([(2, 1), (60, 7), (61, 7)], 62, 7, 0)],
    [([0, -1], -2, 6)],
    [([0, 2, 4], 4, 4)],
    [10, 2],
    [4],
    [([100, 100, 100], 100)],
    [([100, 100, 100], 100, 2)],
    [(4, 2, 4)],
    [('x', 11, 0)],
    [([(2, 1, 2), (2, 1, 2), (2, 1, 2), (2, 1, 2), (2, 1, 2), (2, 1, 2)], 2, 1, 2)],
    [(4, 5, 6, 4)],
    [10],
    [100],
    [101],
    [102],
    [15],
    [21, 21],
    [30, 5],
    [6, 1],
    [6],
    [10, [0, 1]],
    [41],
    [10],
    [5, 6],
]
assert len(got) == len(expected)
for n, want in enumerate(expected):
    assert got[n] == want, "line %d: %s" % (n, got[n])
print("ok")
