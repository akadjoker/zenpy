def err(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"

def too_many():
    for a, b in ["1 2 3".split()]:
        pass

def not_enough():
    for a, b in [[1]]:
        pass

def not_iterable():
    for a, b in [5]:
        pass

assert err(too_many) == "ValueError: too many values to unpack (expected 2)"
assert err(not_enough) == "ValueError: not enough values to unpack (expected 2, got 1)"
assert err(not_iterable) == "TypeError: cannot unpack non-iterable int object"

out = []
for a, *b in [[1, 2, 3], [4], "xyz"]:
    out.append((a, b))
assert out == [(1, [2, 3]), (4, []), ("x", ["y", "z"])]

out = []
for *a, b in [[1, 2, 3], [4]]:
    out.append((a, b))
assert out == [([1, 2], 3), ([], 4)]

out = []
for (a, b) in [[1, 2], (3, 4), "xy"]:
    out.append(a + b if a != "x" else a)
assert out == [3, 7, "x"]

out = []
for i, (a, b) in enumerate([[1, 2], [3, 4]]):
    out.append(i + a + b)
assert out == [3, 8]

out = []
for k, v in {"a": 1, "b": 2}.items():
    out.append(k + str(v))
assert out == ["a1", "b2"]

for _, x in [[1, 2]]:
    assert x == 2

def gen():
    yield 1
    yield 2

n = 0
for a, b in [gen(), gen()]:
    n += a + b
assert n == 6
