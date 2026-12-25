# class P(namedtuple(...)), class Square(Shape, tag="sq"), __ne__ next to __eq__, UserDict, ascii(), a doc in one line
import copy
from collections import UserDict, defaultdict, namedtuple


class Point3(namedtuple("Point3", "x y z")):
    __slots__ = ()

    @property
    def total(self):
        return self.x + self.y + self.z

    def __add__(self, other):
        return Point3(*(a + b for a, b in zip(self, other)))


p = Point3(1, 2, 3)
assert p.total == 6 and p + Point3(1, 1, 1) == Point3(2, 3, 4) and p == (1, 2, 3)
assert repr(p) == "Point3(x=1, y=2, z=3)" and p._replace(x=5).total == 10


class Shape:
    registry = {}

    def __init_subclass__(cls, tag=None, **more):
        super().__init_subclass__(**more)
        Shape.registry[tag or cls.__name__.lower()] = cls


class Square(Shape, tag="sq"):
    sides = 4


class Circle(Shape):
    pass


def local():
    n = 3

    class Tri(Shape, tag="t" * n):
        sides = n

    return Tri


Tri = local()
assert sorted(Shape.registry) == ["circle", "sq", "ttt"] and Shape.registry["sq"].sides == 4 and Tri.sides == 3
try:
    class Wrong(Point3, tag=1):
        pass
    assert False
except TypeError as e:
    assert str(e) == "Wrong.__init_subclass__() takes no keyword arguments"


class Vec:
    def __init__(self, x):
        self.x = x

    def __eq__(self, other):
        return isinstance(other, Vec) and self.x == other.x

    def __ne__(self, other: "Vec") -> bool:
        """The other way round."""
        return not self == other


assert Vec(1) == Vec(1) and Vec(1) != Vec(2) and not Vec(1) != Vec(1)


class Lower(UserDict):
    def __setitem__(self, key, value):
        super().__setitem__(key.lower(), value)

    def __missing__(self, key):
        return "no " + key


low = Lower({"A": 1}, B=2)
low["C"] = 3
assert low.data == {"a": 1, "b": 2, "c": 3} and low["a"] == 1 and low["Z"] == "no Z" and "c" in low and len(low) == 3
other = low.copy()
other["d"] = 4
assert "d" not in low and type(copy.copy(low)) is Lower


def names(**kw):
    return sorted(kw)


groups = defaultdict(list)
groups["x"].append(1)
assert names(**groups) == ["x"] and {**groups, "y": 2} == {"x": [1], "y": 2}
assert ascii("é€𝄞a'") == '"\\xe9\\u20ac\\U0001d11ea\'"' and ascii([1, "ñ"]) == "[1, '\\xf1']"


def short(x): "Doubles it."; return x * 2


assert short.__doc__ == "Doubles it." and short(2) == 4
words = ["a", "b", "", "c"]
got = []
for word in iter(lambda: words.pop(0), ""):
    got.append(word)
assert got == ["a", "b"] and words == ["c"]


def countdown(n):
    left = [n]

    def step():
        left[0] -= 1
        return left[0]

    return list(iter(step, 0))


assert countdown(4) == [3, 2, 1]
d = {"id": 1, "name": 2}
assert d.keys() >= {"id"} and d.keys() > {"id"} and {"id"} <= d.keys() and {"id"} < d.keys()
assert not d.keys() > {"id", "name"} and d.keys() <= {"id", "name"} and not {"x"} <= d.keys()
print("ok")
