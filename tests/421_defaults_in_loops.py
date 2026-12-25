# Each function made in a loop keeps the default it had when it was made, whatever else the loop's body declares.
lines = []
def show(value):
    lines.append(repr(value))
def a():
    out = []
    for i in range(3):
        class C:
            def m(self, k=i): return k
            z = 1
        x = 1
        out.append(C())
    return [c.m() for c in out]
show(a())
def b():
    out = []
    for i in range(3):
        def f(*, k=i, j=[i]): return k, j
        x = 1
        out.append(f)
    return [f() for f in out]
show(b())
out = []
for i in range(3):
    def f(p=i, q=(i, 1)): return p, q
    x = 5
    g = lambda: 0
    out.append(f)
show([f() for f in out])
def deco(fn):
    return lambda: (fn(), fn.__name__)
def c():
    out = []
    for i in range(3):
        @deco
        def f(n=i): return n if n > 1 else f
        x = 1
        out.append(f)
    return [f()[1] for f in out]
show(c())
def d():
    i = 0
    out = []
    while i < 3:
        def f(n, k=i): return (k, i) if n == 0 else f(n - 1, k)
        y = i
        out.append(f)
        i += 1
    return [g(2) for g in out]
show(d())
def e():
    for i in range(2):
        def f(k=i): return k
        yield f
        x = 1
show([f() for f in list(e())])
def g():
    out = []
    for i in range(2):
        for j in range(2):
            def f(a=i, b=j): return a, b
            z = 0
            out.append(f)
    return [f() for f in out]
show(g())
def a():
    out = []
    for i in range(3):
        def f(p, i=i): return i
        g = lambda p: p
        out.append(f)
    return [f(0) for f in out]
show(a())
def b():
    out = []
    for i in range(3):
        def f(p, i=i): return i
        def g(p): return p
        out.append(f)
    return [f(0) for f in out]
show(b())
def c():
    out = []
    for i in range(3):
        def f(p, i=i): return i
        x = 5
        out.append(f)
    return [f(0) for f in out]
show(c())
def d():
    out = []
    for i in range(3):
        f = lambda p, i=i: i
        g = lambda p: p
        out.append(f)
    return [f(0) for f in out]
show(d())
def e():
    out = []
    i = 0
    while i < 3:
        def f(p=i): return p
        g = lambda: 0
        out.append(f)
        i += 1
    return [f() for f in out]
show(e())
def h(i):
    def f(p=i): return p
    g = lambda: 0
    return f
x = [h(1), h(2)]
show([k() for k in x])
def a(i):
    f = lambda p=i: (p, later)
    later = 3
    return f()
show(a(1))
def b(i):
    f = lambda p=i: (p, later, w)
    later = 3
    if (w := 5): pass
    later = 4
    return f()
show(b(1))
def c(i):
    def f(p=i): return p, later, g()
    later = 3
    def g(): return later
    later = 4
    return f()
show(c(1))
def d():
    fs = []
    for i in range(3):
        f = lambda p=i: (p, later)
        fs.append(f)
        later = i
    later = 9
    return [f() for f in fs]
show(d())

expected = [
    '[0, 1, 2]',
    '[(0, [0]), (1, [1]), (2, [2])]',
    '[(0, (0, 1)), (1, (1, 1)), (2, (2, 1))]',
    "['f', 'f', 'f']",
    '[(0, 3), (1, 3), (2, 3)]',
    '[0, 1]',
    '[(0, 0), (0, 1), (1, 0), (1, 1)]',
    '[0, 1, 2]',
    '[0, 1, 2]',
    '[0, 1, 2]',
    '[0, 1, 2]',
    '[0, 1, 2]',
    '[1, 2]',
    '(1, 3)',
    '(1, 4, 5)',
    '(1, 4, 4)',
    '[(0, 9), (1, 9), (2, 9)]',
]
assert len(lines) == len(expected)
for got, want in zip(lines, expected):
    assert got == want, got + ' != ' + want
print('ok')
