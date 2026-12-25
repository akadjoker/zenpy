# class Scope(dict), class Stack(list), class Pair(tuple)
import copy
import json


class Scope(dict):
    def __init__(self, parent=None, **names):
        super().__init__(names)
        self.parent = parent

    def __missing__(self, name):
        if self.parent is None:
            raise KeyError(name)
        return self.parent[name]


top = Scope(a=1, b=2)
inner = Scope(top, b=3)
assert inner["a"] == 1 and inner["b"] == 3
assert "a" not in inner and "b" in inner
assert inner.get("a") is None
assert len(top) == 2 and list(top) == ["a", "b"]
try:
    inner["zz"]
    assert False
except KeyError as e:
    assert e.args == ("zz",)
assert isinstance(top, dict) and isinstance(top, Scope) and not isinstance(top, list)
assert repr(top) == "{'a': 1, 'b': 2}" and str(top) == repr(top)
assert top == {"a": 1, "b": 2} and {"a": 1, "b": 2} == top and top != inner
assert json.dumps({"scope": top}) == '{"scope": {"a": 1, "b": 2}}'
assert {**top, "c": 3} == {"a": 1, "b": 2, "c": 3}
assert dict(top) == {"a": 1, "b": 2}
assert "%(a)s-%(b)s" % top == "1-2"
assert "{a}".format_map(top) == "1"
assert top | {"c": 3} == {"a": 1, "b": 2, "c": 3} and type(top | {}) is dict


def names(**kw):
    return sorted(kw)


assert names(**top) == ["a", "b"]
plain = {}
plain.update(top)
assert plain == top
match top:
    case {"a": 1, **rest}:
        assert rest == {"b": 2}
    case _:
        assert False


class Lower(dict):
    """Keys in lower case; no __init__ of its own."""

    def __setitem__(self, key, value):
        super().__setitem__(key.lower(), value)

    def __getitem__(self, key):
        return super().__getitem__(key.lower())


low = Lower([("x", 1)], y=2)
low["ABC"] = 3
assert low["Abc"] == 3 and low["X"] == 1
assert low.pop("y") == 2 and low.pop("y", None) is None
assert sorted(low.items()) == [("abc", 3), ("x", 1)]
del low["x"]
assert low.keys() == {"abc"} and list(low.values()) == [3]
low.clear()
assert not low
low.setdefault("k", []).append(1)
assert low == {"k": [1]}


class Counts(dict):
    def __init__(self):     # without super().__init__()
        self.total = 0

    def add(self, key):
        self[key] = self.get(key, 0) + 1
        self.total += 1


c = Counts()
for letter in "banana":
    c.add(letter)
assert c == {"b": 1, "a": 3, "n": 2} and c.total == 6
assert max(c, key=c.get) == "a"
other = copy.copy(c)
other["z"] = 1
assert "z" not in c and other.total == 6 and type(other) is Counts
deep = copy.deepcopy(low)
deep["k"].append(2)
assert low == {"k": [1]}


class Attr(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name)

    def __init__(self, *args, **kwargs):
        dict.__init__(self, *args, **kwargs)


at = Attr({"one": 1}, two=2)
assert at.one + at.two == 3
assert not hasattr(at, "three")
assert sorted(Attr.fromkeys("ab", 0).items()) == [("a", 0), ("b", 0)]


class Stack(list):
    def push(self, x):
        self.append(x)
        return self

    @property
    def top(self):
        return self[-1]


s = Stack([3, 1])
s.push(2).push(5)
assert s.top == 5 and len(s) == 4 and s == [3, 1, 2, 5] and [3, 1, 2, 5] == s
assert isinstance(s, list) and not isinstance(s, tuple)
assert sorted(s) == [1, 2, 3, 5] and s[1:3] == [1, 2] and sum(s) == 11 and max(s) == 5
s.sort(reverse=True)
assert s == [5, 3, 2, 1] and s.index(2) == 2 and s.count(9) == 0
s[0] = 9
s[1:3] = [7]
del s[-1]
assert s == [9, 7] and repr(s) == "[9, 7]"
s += (1, 2)
assert type(s) is Stack and s == [9, 7, 1, 2]
assert s + [0] == [9, 7, 1, 2, 0] and [0] + s == [0, 9, 7, 1, 2]
assert [*s] == list(s) and 7 in s and [x for x in reversed(s)] == [2, 1, 7, 9]
assert json.dumps(s) == "[9, 7, 1, 2]"
first, *others = s
assert first == 9 and others == [7, 1, 2]
match s:
    case [a, *_, z]:
        assert (a, z) == (9, 2)
    case _:
        assert False
assert not Stack() and ", ".join(Stack("abc")) == "a, b, c"


class Pair(tuple):
    def __new__(cls, a, b):
        return super().__new__(cls, (a, b))

    @property
    def total(self):
        return self[0] + self[1]


p = Pair(1, 2)
assert p.total == 3 and p == (1, 2) and isinstance(p, tuple)
x, y = p
assert (x, y) == (1, 2) and {p: "x"}[(1, 2)] == "x" and repr(p) == "(1, 2)"
assert Pair(1, 3) > p and sorted([Pair(2, 0), p]) == [(1, 2), (2, 0)]


class Child(Scope):
    def __init__(self, n):
        super().__init__(None, n=n)


assert Child(4)["n"] == 4 and isinstance(Child(1), dict)


class Point:
    def __new__(cls, x, y=0, **more):
        self = object.__new__(cls)
        self.at = (x, y, more)
        return self


assert Point(1, y=5, z=6).at == (1, 5, {"z": 6}) and Point(1).at == (1, 0, {})


class Both:
    def __new__(cls, *args, **kwargs):
        self = object.__new__(cls)
        self.made = (args, kwargs)
        return self

    def __init__(self, *args, **kwargs):
        self.given = (args, kwargs)


b = Both(1, k=2)
assert b.made == b.given == ((1,), {"k": 2})
print("ok")
