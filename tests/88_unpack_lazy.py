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
