# `for ... in zip(...)` and `enumerate(...)` step their arguments while the loop runs, as Python's iterators do:
# a list the body changes is seen, a generator is pulled one item at a time.

def live():
    v = [1, 1, 1, 1]
    for i, x in enumerate(v):
        if i + 1 < len(v):
            v[i + 1] += x
    assert v == [1, 2, 3, 4], v

    a = [1, 2, 3]
    b = [10, 20, 30]
    for x, y in zip(a, b):
        b[2] = 99
    assert (x, y) == (3, 99)

    q = [1, 2]
    steps = 0
    for i, x in enumerate(q):
        steps += 1
        if len(q) < 5:
            q.append(x)
    assert steps == 5 and q == [1, 2, 1, 2, 1]

    shrink = [1, 2, 3, 4]
    seen = []
    for x, y in zip(shrink, shrink):
        seen.append(x)
        shrink.pop()
    assert seen == [1, 2]

live()

class Count:
    def __init__(self, n):
        self.n = n
    def __iter__(self):
        for i in range(self.n):
            yield i

class Indexed:
    def __getitem__(self, i):
        if i >= 3:
            raise IndexError
        return i * 10

pulled = []
def forever():
    n = 0
    while True:
        pulled.append(n)
        yield n
        n += 1

def kinds():
    out = []
    for a, b, c in zip("abcd", {"k1": 1, "k2": 2, "k3": 3}, range(10, 20)):
        out.append((a, b, c))
    assert out == [("a", "k1", 10), ("b", "k2", 11), ("c", "k3", 12)], out

    for i, x in enumerate(forever()):
        if i == 3:
            break
    assert x == 3 and pulled == [0, 1, 2, 3]

    got = []
    for i, x in zip(forever(), [7, 8]):
        got.append((i, x))
    assert got == [(0, 7), (1, 8)]

    assert [p for p in zip(Count(3), Indexed())] == [(0, 0), (1, 10), (2, 20)]
    total = []
    for a, b in zip(Count(5), Indexed()):
        total.append(a + b)
    assert total == [0, 11, 22]

    it = iter([1, 2, 3, 4, 5])
    pairs = []
    for a, b in zip(it, it):
        pairs.append((a, b))
    assert pairs == [(1, 2), (3, 4)]

    s = {3}
    for i, x in enumerate(s):
        assert (i, x) == (0, 3)

kinds()

def targets():
    # the item left by a source that ran out is not assigned
    x = y = None
    for x, y in zip([1, 2, 3], [4, 5]):
        pass
    assert (x, y) == (2, 5)

    for pair in zip([1], [2]):
        assert pair == (1, 2)
    for triple in zip([1], [2], [3]):
        assert triple == (1, 2, 3)
    for one in zip([1, 2]):
        pass
    assert one == (2,)
    for item in enumerate("ab", 5):
        pass
    assert item == (6, "b")

    for i, (a, b) in enumerate(zip([1, 2], [3, 4]), start=1):
        pass
    assert (i, a, b) == (2, 2, 4)

    for _, c in enumerate("xyz"):
        pass
    assert c == "z"

    class P:
        pass
    p = P()
    d = {}
    for p.i, d["v"] in enumerate([9, 8]):
        pass
    assert p.i == 1 and d == {"v": 8}

    closures = []
    for i, x in enumerate([5, 6]):
        closures.append(lambda: x + i)
    assert closures[0]() == 7

    n = 0
    for i, x in enumerate([1, 2, 3, 4, 5]):
        if x == 2:
            continue
        for a, b in zip([x], [i]):
            n += a * 10 + b
        if x == 4:
            break
    assert n == 85 and i == 3 and x == 4

targets()

for gi, gx in enumerate([4, 5, 6]):
    pass
assert gi == 2 and gx == 6
for za, zb in zip("ab", "cd"):
    pass
assert za + zb == "bd"
for gp in zip([1], [2]):
    pass
assert gp == (1, 2)

def errors():
    def raises(f, kind):
        try:
            f()
        except TypeError:
            return kind == "T"
        except ValueError:
            return kind == "V"
        return False

    def non_iterable():
        for a, b in zip([], 5):
            pass

    def none_source():
        for i, x in enumerate(None):
            pass

    def bad_start():
        for i, x in enumerate([1], "a"):
            pass

    def too_few_names():
        for a, b, c in zip([1], [2]):
            pass

    def dict_grows():
        d = {1: 1}
        for i, k in enumerate(d):
            d[k + 1] = 1

    def generator_raises():
        def g():
            yield 1
            raise ValueError("inside")
        for a, b in zip(g(), [1, 2, 3]):
            pass

    assert raises(non_iterable, "T")
    assert raises(none_source, "T")
    assert raises(bad_start, "T")
    assert raises(too_few_names, "V")
    assert raises(generator_raises, "V")
    try:
        dict_grows()
        assert False
    except RuntimeError:
        pass

errors()

# an iterable that is more than the call keeps the builtin
def other_shapes():
    n = 0
    for a in list(zip([1, 2], [3, 4])):
        n += a[1]
    for a, b in sorted(zip([2, 1], [3, 4])):
        n = n * 10 + a
    for a, b in zip([1, 2], [3, 4], strict=True):
        n += b
    for i, x in enumerate(x for x in [7, 8]):
        n += x
    assert n == 734, n

other_shapes()

print("ok")
