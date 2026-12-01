def naturals():
    n = 0
    while True:
        yield n
        n += 1

g = naturals()
try:
    a, b = g
    assert False
except ValueError as e:
    assert str(e) == "too many values to unpack (expected 2)"
assert next(g) == 3

try:
    a, b = range(1000000000000)
    assert False
except ValueError as e:
    assert str(e) == "too many values to unpack (expected 2)"

a, b = range(2)
assert (a, b) == (0, 1)

x, y = Float32Array(2)
assert x == 0.0 and y == 0.0
b = Int32Array(3)
b[0] = 7
b[2] = 9
p, q, r = b
assert (p, q, r) == (7, 0, 9)
u, *v = Uint8Array(3)
assert u == 0 and len(v) == 2
vx, vy = Vec2(1, 2)
assert (vx, vy) == (1.0, 2.0)
try:
    a, b = 1.5
except TypeError as e:
    assert str(e) == "cannot unpack non-iterable float object"
