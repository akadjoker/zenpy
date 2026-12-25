# collections.abc in isinstance() and as base classes, r"..." with two quotes in a row, "%" with a dict, vars() of a None
# attribute, exclusive files. The same results in CPython.
import os
import tempfile
from collections import Counter, OrderedDict, defaultdict, deque
from collections.abc import (Callable, Collection, Hashable, Iterable, Iterator, Mapping, MutableMapping, MutableSequence,
                             Sequence, Sized)


def numbers():
    yield 1


class Box:
    def __iter__(self):
        return iter([1])

    def __len__(self):
        return 1


KINDS = [Iterable, Iterator, Sequence, MutableSequence, Mapping, MutableMapping, Sized, Collection, Callable, Hashable]


def kinds(x):
    return "".join(["x" if isinstance(x, kind) else "." for kind in KINDS])


assert kinds({}) == "x...xxxx.."
assert kinds([]) == "x.xx..xx.."
assert kinds((1,)) == "x.x...xx.x"
assert kinds("a") == "x.x...xx.x"
assert kinds(range(3)) == "x.x...xx.x"
assert kinds({1}) == "x.....xx.."
assert kinds(numbers()) == "xx.......x"
assert kinds(print) == "........xx"
assert kinds(5) == ".........x"
assert kinds(Box()) == "x.....x..x"
assert isinstance([], (Mapping, Iterable)) and not isinstance(5, (Mapping, Iterable))
for d in (defaultdict(int), OrderedDict(), Counter()):
    assert isinstance(d, dict) and isinstance(d, Mapping)
assert not isinstance(deque(), dict)


class Layered(Mapping):
    def __init__(self, *layers):
        self.layers = layers

    def __getitem__(self, key):
        for layer in self.layers:
            if key in layer:
                return layer[key]
        raise KeyError(key)

    def __iter__(self):
        return iter(sorted({key for layer in self.layers for key in layer}))

    def __len__(self):
        return len(list(iter(self)))


m = Layered({"a": 1}, {"a": 2, "b": 3})
assert m.get("a") == 1 and m.get("z", 9) == 9 and "b" in m and "z" not in m
assert list(m.items()) == [("a", 1), ("b", 3)] and list(m.keys()) == ["a", "b"] and list(m.values()) == [1, 3]
assert m == {"a": 1, "b": 3} and dict(m) == {"a": 1, "b": 3}
assert isinstance(m, Mapping) and not isinstance(5, Layered)


class Steps(Iterator):
    def __init__(self, n):
        self.n = n

    def __next__(self):
        if self.n == 0:
            raise StopIteration
        self.n -= 1
        return self.n


assert list(Steps(3)) == [2, 1, 0]


class Lower(MutableMapping):
    def __init__(self):
        self.d = {}

    def __getitem__(self, key):
        return self.d[key.lower()]

    def __setitem__(self, key, value):
        self.d[key.lower()] = value

    def __delitem__(self, key):
        del self.d[key.lower()]

    def __iter__(self):
        return iter(self.d)

    def __len__(self):
        return len(self.d)


low = Lower()
low.update({"A": 1}, B=2)
low.setdefault("a", 5)
low.setdefault("C", 7)
assert low.pop("A") == 1 and low.pop("A", None) is None and "b" in low and dict(low) == {"b": 2, "c": 7}
low.clear()
assert len(low) == 0

assert r'a""b' == "a" + '"' * 2 + "b" and len(r'""') == 2
assert r"""x\"" y""" == "x\\" + '"' * 2 + " y"

assert "text" % {"a": 1} == "text" and "%(a)s 5%%" % {"a": 1, "b": 2} == "1 5%"
try:
    "text" % (1,)
    assert False
except TypeError:
    pass


class Bag:
    pass


bag = Bag()
setattr(bag, "x", None)
bag.y = None
assert vars(bag) == {"x": None, "y": None}

with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "f")
    with open(path, "x") as f:
        f.write("1")
    for mode in ("x", "xb", "x+"):
        try:
            open(path, mode)
            assert False
        except FileExistsError:
            pass
    with open(path + "2", "xb") as f:
        f.write("a".encode())
    assert os.path.getsize(path + "2") == 1
print("OK")
