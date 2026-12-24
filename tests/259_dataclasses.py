# @dataclass: the fields, the methods it writes, field(), frozen, order, inheritance, and the functions of the module.
import dataclasses
from dataclasses import dataclass, field, asdict, astuple, replace, fields, is_dataclass, FrozenInstanceError, InitVar
from typing import ClassVar, List, Optional


@dataclass
class Point:
    """A point."""
    x: int
    y: int = 0


p = Point(1, 2)
assert repr(p) == "Point(x=1, y=2)" and p == Point(1, 2) and p != Point(1, 3) and Point(5).y == 0 and Point(y=3, x=4).x == 4
assert Point.y == 0 and str([p]) == "[Point(x=1, y=2)]" and p != (1, 2) and (p == 5) is False
p.x += 10
assert p.x == 11 and Point.__doc__ == "A point."


def error(f, *args, **kwds):
    try:
        f(*args, **kwds)
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


assert error(Point).startswith("TypeError: Point.__init__() missing 1 required positional argument: 'x'")


@dataclass(order=True)
class Event:
    time: float
    priority: int
    name: str = field(compare=False, default="tick")
    payload: dict = field(compare=False, default_factory=dict, repr=False)
    seen: List[int] = field(
        default_factory=lambda: [1, 2],  # a list for each
        compare=False,
    )

    def late(self, now):
        return now > self.time


a, b, c = Event(1.0, 2), Event(1.0, 3, "x"), Event(0.5, 9)
assert sorted([b, a, c]) == [c, a, b] and a < b and b > a and a <= Event(1.0, 2, "other") and a >= a and not a < a
assert a.payload is not b.payload and a.seen == [1, 2] and a.seen is not b.seen and a.late(2)
assert repr(b) == "Event(time=1.0, priority=3, name='x', seen=[1, 2])" and a == Event(1.0, 2, "whatever")


@dataclass(frozen=True)
class Color:
    r: int = 0
    g: int = 0
    b: int = field(default=7)

    def mixed(self, other):
        return Color(self.r + other.r, self.g + other.g)


red = Color(255)
assert red.r == 255 and red.b == 7 and red.mixed(Color(1, 1)) == Color(256, 1) and {red: "red"}[Color(255)] == "red"
assert repr(red) == "Color(r=255, g=0, b=7)" and hash(red) == hash(Color(255)) and len({red, Color(255), Color(1)}) == 2


def paint():
    red.r = 1


assert error(paint) == "FrozenInstanceError: cannot assign to field 'r'" and isinstance(FrozenInstanceError("x"), AttributeError)


@dataclass
class Base:
    kind: str
    tags: list = field(default_factory=list)

    def describe(self):
        return self.kind + "/" + ",".join(self.tags)


@dataclass
class Child(Base):
    size: Optional[int] = None
    kind: str = "child"
    count: ClassVar[int] = 3
    scale: InitVar[int] = 1
    area: int = field(init=False)

    def __post_init__(self, scale):
        self.area = (self.size or 0) * scale


kid = Child("k", ["a"], 4, scale=5)
assert kid.describe() == "k/a" and kid.area == 20 and Child.count == 3 and Child(kind="z").kind == "z"
assert repr(kid) == "Child(kind='k', tags=['a'], size=4, area=20)" and isinstance(kid, Base) and kid != Base("k", ["a"])
assert [f.name for f in fields(kid)] == ["kind", "tags", "size", "area"] and fields(Point)[1].default == 0

nested = Base("n", [Point(1, 2), {"p": Point(3)}])
assert asdict(nested) == {"kind": "n", "tags": [{"x": 1, "y": 2}, {"p": {"x": 3, "y": 0}}]}
assert list(asdict(Point(8, 9))) == ["x", "y"] and list(astuple(Point(8, 9))) == [8, 9] and asdict(red)["b"] == 7
moved = replace(Point(1, 2), y=5)
assert moved == Point(1, 5) and replace(red, g=9) == Color(255, 9)
assert is_dataclass(Point) and is_dataclass(kid) and not is_dataclass(5) and not is_dataclass(FrozenInstanceError)
assert error(asdict, 5) == "TypeError: asdict() should be called on dataclass instances"


@dataclasses.dataclass
class Dotted:
    v: float = 1.5

    def __repr__(self):
        return "<" + str(self.v) + ">"


assert repr(Dotted(2.5)) == "<2.5>"


@dataclass
class Empty: pass


assert Empty() == Empty() and repr(Empty()) == "Empty()"


@dataclass(kw_only=True)
class Named:
    a: int
    b: int = 2


assert Named(b=1, a=3).a == 3 and error(Named, 1).startswith("TypeError: ")


def local():
    @dataclass
    class Inside:
        n: int
        items: list = field(default_factory=list)
    one = Inside(1)
    one.items.append(2)
    return one, Inside(1).items


assert str(local()[0]) == "local.<locals>.Inside(n=1, items=[2])" or str(local()[0]) == "Inside(n=1, items=[2])"
assert local()[1] == []


def line():
    raise ValueError("where")


try:
    line()
except ValueError as e:
    assert e.__traceback__ is not None
print("ok")
