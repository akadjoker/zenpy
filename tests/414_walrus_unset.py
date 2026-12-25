# A name that `:=` binds has no value while the right side of the first one is read.
def t(f, *a):
    try: print(f.__name__, f(*a))
    except Exception as e: print(f.__name__, type(e).__name__, e)
def a1():
    (b := b + 1)
    return b
def a2():
    print(b := b + 1)
def a3():
    if c := c: return c
def a4(n):
    while (d := d - 1): pass
def a5():
    return [e := 1, e, e + 1]
def a6(xs):
    return [last := x for x in xs], last
def a7():
    (f := lambda n: 1 if n < 2 else n * f(n - 1))
    return f(5)
def a8():
    g = 3
    (g := g + 1)
    return g
def a9():
    return (h := (i := 2) + i) + h + i
def a10():
    return (h := (i := i + 2)) + h
def a11(d):
    return d[k := "a"], k
def a12(x):
    if x: (m := 1)
    (m := m + 1)
    return m
def a13(xs):
    total = 0
    return [total := total + x for x in xs], total
def a14(xs):
    return [tot := tot + x for x in xs]
def a15():
    s = (n := 4, n + 1, {n: n, (z := n): z})
    return s, f"{n}{z}"
def a16():
    p = q = (r := 2) if (r := 1) else r
    return p, q, r
for f, a in ((a1,()),(a2,()),(a3,()),(a4,(1,)),(a5,()),(a6,([1,2],)),(a7,()),(a8,()),(a9,()),(a10,()),(a11,({"a":1},)),(a12,(0,)),(a12,(1,)),(a13,([1,2],)),(a14,([1,2],)),(a15,()),(a16,())): t(f, *a)


def nested():
    if (v := (w := [1, 2, 3])[(x := 1)]) and (y := v + x):
        return v, w, x, y


def loops(n):
    out = []
    while (k := n) > 0:
        n -= 1
        out.append(k)
    while (z := z + 1 if out else 0):
        out.append(z)
    return out


def argument(f):
    return f(q := 2, q + 1, key=(s := q * 2)), s


t(nested)
t(loops, 3)
t(argument, lambda a, b, key: (a, b, key))
