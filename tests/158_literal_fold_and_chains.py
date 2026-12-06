# -literal folded at compile time, bool/None assigned straight into a local, two-link chains as a condition
x = 5
assert (-1, -0.5, -x, -(-1), - -2, -2 ** 2, 3 - -1) == (-1, -0.5, -5, 1, 2, -4, 4)
assert str(-0.0) == "-0.0" and -0.0 == 0.0
assert -32768 == 0 - 32768 and -32767 == 0 - 32767 and -1.5e300 < 0

def sign(v):
    if v > -3:
        return -1
    return -2.5

assert sign(0) == -1 and sign(-9) == -2.5

def flags(a):
    alone = True
    n = 5
    for i in [1, 2]:
        if i > a:
            alone = False
            n = None
    return alone, n

assert flags(0) == (False, None) and flags(5) == (True, 5)

def chains(x, w, y):
    r = []
    if 0 <= x < w:
        r.append(1)
    if 0 <= x < w and y > 2:
        r.append(2)
    if y > 2 or 0 <= x < w:
        r.append(3)
    if 0 <= x < w or y > 2 and 1 <= y <= 5:
        r.append(4)
    if not (0 <= x < w):
        r.append(5)
    if 0 < x == y:
        r.append(6)
    i = 0
    while 0 <= i < 3:
        i += 1
    r.append(i)
    if 1 < x < 2 < w < 9:
        r.append(7)
    return r

assert chains(-1, 4, 0) == [5, 3]
assert chains(-1, 4, 3) == [3, 4, 5, 3]
assert chains(2, 4, 2) == [1, 3, 4, 6, 3]
assert chains(9, 4, 1) == [5, 3]

class V:
    def __init__(s, v): s.v = v
    def __lt__(s, o): return s.v < (o.v if isinstance(o, V) else o)
    def __le__(s, o): return s.v <= (o.v if isinstance(o, V) else o)

if not (V(1) <= V(2) < V(5)):
    assert False
if V(7) <= V(2) < V(5):
    assert False
if not ("a" <= "b" < "c" and 1 < 2.5 < 3):
    assert False
