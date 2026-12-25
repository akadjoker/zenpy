# Several targets from an expression that only ends in a call: `t or f()`, `t if c else f()`.
lines = []
def show(*values):
    lines.append(' '.join(str(v) for v in values))
def f(): return (5, 6, 7, 8)
def two(): return 5, 6
class K:
    def m(self): return (5, 6, 7, 8)
k = K()
box = (1, 2, 3, 4)
def g(box=None):
    a, b, c, d = box or f()
    return [a, b, c, d]
def g2(box=None):
    a, b, c, d = box or k.m()
    return [a, b, c, d]
def g3(box=None):
    a, b, c, d = box if box else f()
    return [a, b, c, d]
def g4(box=None):
    a, b, c, d = f() if not box else box
    return [a, b, c, d]
def g5(box=None):
    a, b, c, d = box and f() or box or k.m()
    return [a, b, c, d]
def g6(box=None):
    a, *b = box or f()
    return [a, b]
def g7(box=None):
    (a, b), c = (box or two()), 1
    return [a, b, c]
def g8(box=None):
    x = [0, 0, 0, 0]
    x[0], x[1], x[2], x[3] = box or f()
    return x
def g9(box=None):
    a, b, c, d = f() or box
    return [a, b, c, d]
def g10(box=None):
    a = b, c, d, e = box or f()
    return [a, b, c, d, e]
def r(box=None):
    return box or f()
def g11(box=None):
    a, b, c, d = r(box)
    return [a, b, c, d]
def g12(box=None):
    global G1, G2
    G1, G2, x, y = box or f()
    return [G1, G2, x, y]
def g13(box=None):
    a, b, c, d = (box or f())
    return [a, b, c, d]
def g14(box=None):
    a, b, c, d = box or (lambda: (5, 6, 7, 8))()
    return [a, b, c, d]
def g15(box=None):
    a, b, c, d = (v := box or f())
    return [a, b, c, d]
def g16(box=None):
    a, b, c, d = box or sorted(f())
    return [a, b, c, d]
def g17(box=None):
    a, b, c, d = f() if box is None else box
    return [a, b, c, d]
for fn in (g, g2, g3, g4, g5, g6, g8, g9, g10, g11, g12, g13, g14, g15, g16, g17):
    show(fn(box), fn())
show(g7((1, 2)), g7())
a, b, c, d = box or f()
show(a, b, c, d)
a, b, c, d = None or f()
show(a, b, c, d)
def g18(c):
    a, b = two() if c else (f() if not c else 0)[2:]
    return a, b
show(g18(True), g18(False))
def g19(xs):
    a, b, c, d = max(xs, key=lambda x: x[0] or 1) if xs else f()
    return a, b, c, d
show(g19([box, (9, 9, 9, 9)]), g19([]))
def g20(c):
    a, b = two() if c else k.m() [:2]
    a, b = b, a
    return a, b
show(g20(1), g20(0))
def g21(c):
    a, b = pair(1 if c else 2, c or 3)
    return a, b
def pair(x, y): return y, x
show(g21(0), g21(4))
try:
    a, b, c = box or f()
except ValueError as e:
    show(e)

expected = [
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[5, 6, 7, 8] [5, 6, 7, 8]',
    '[1, [2, 3, 4]] [5, [6, 7, 8]]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[5, 6, 7, 8] [5, 6, 7, 8]',
    '[(1, 2, 3, 4), 1, 2, 3, 4] [(5, 6, 7, 8), 5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 3, 4] [5, 6, 7, 8]',
    '[1, 2, 1] [5, 6, 1]',
    '1 2 3 4',
    '5 6 7 8',
    '(5, 6) (7, 8)',
    '(9, 9, 9, 9) (5, 6, 7, 8)',
    '(6, 5) (6, 5)',
    '(3, 2) (4, 1)',
    'too many values to unpack (expected 3)',
]
assert len(lines) == len(expected)
for got, want in zip(lines, expected):
    assert got == want, got + ' != ' + want
print('ok')
