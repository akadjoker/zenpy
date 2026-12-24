# J62 A8, A9, A10, D: keys by __eq__/__hash__, __delitem__, slices to __getitem__, bool operators, bool indexes.
class Key:
    def __init__(self, v):
        self.v = v

    def __hash__(self):
        return hash(self.v)

    def __eq__(self, other):
        return self.v == (other.v if isinstance(other, Key) else other)


d = {"a": 1, (1, 2): 2, 7: 3}
assert d[Key("a")] == 1 and d[Key((1, 2))] == 2 and d[Key(7)] == 3
assert Key("a") in d and Key("b") not in d
d[Key("a")] = 9
assert len(d) == 3 and d["a"] == 9
assert {(Key(1), 2): "x"}[(Key(1), 2)] == "x"


class Box:
    def __init__(self):
        self.items = {"x": 1}
        self.seen = []

    def __getitem__(self, k):
        if isinstance(k, slice):
            return ["slice", k.start, k.stop, k.step]
        return self.items[k]

    def __setitem__(self, k, v):
        self.seen.append(k)

    def __delitem__(self, k):
        del self.items[k]


b = Box()
del b["x"]
assert b.items == {}
assert b[1:2] == ["slice", 1, 2, None]
assert b[::3] == ["slice", None, None, 3]
b[1:4] = 5
assert b.seen[0].start == 1 and b.seen[0].stop == 4

assert (True & True) is True and (True | False) is True and (True ^ True) is False
assert True & 3 == 1 and (True & 1) is not True

pair = ("no", "yes")
assert pair[True] == "yes" and pair[False] == "no" and "ab"[True] == "b" and range(5, 9)[True] == 6
states = ["idle", "hacked", "idle", "hacked", "hacked"]
colors = []
for s in states * 20:
    colors.append(("blue", "pink")[s == "hacked"])
assert colors[:5] == ["blue", "pink", "blue", "pink", "pink"] and colors.count("pink") == 60


def pick(names, flags):
    n = 0
    for f in flags:
        n += len(names[f])
    return n


assert pick(["a", "bbb"], [True, False, True] * 10) == 70
xs = [1, 2, 3]
xs[True] = 9
del xs[False]
assert xs == [9, 3]


class P:
    pass


tries = ((lambda a, b: a >= b, ">="), (lambda a, b: a > b, ">"), (lambda a, b: a < b, "<"), (lambda a, b: a <= b, "<="))
for op, text in tries:
    try:
        op(P(), P())
        assert False
    except TypeError as e:
        assert str(e) == "'" + text + "' not supported between instances of 'P' and 'P'", str(e)
low, high = 1, "a"
try:
    if low > high:
        pass
    assert False
except TypeError as e:
    assert str(e) == "'>' not supported between instances of 'int' and 'str'"
print("ok")
