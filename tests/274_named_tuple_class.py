# `class P(NamedTuple)`, with defaults, methods and a subclass. Expected values from CPython.
import typing
from typing import List, NamedTuple, Optional


class Point(NamedTuple):
    """A point."""
    x: int
    y: int = 0

    def norm(self) -> float:
        return (self.x ** 2 + self.y ** 2) ** 0.5

    @property
    def flipped(self) -> "Point":
        return Point(self.y, self.x)


class Row(typing.NamedTuple):
    name: str
    tags: List[str] = []
    at: Optional[Point] = None


p = Point(3, 4)
assert p.x == 3 and p[1] == 4 and p[-1] == 4 and len(p) == 2 and p.norm() == 5.0
assert str(p) == repr(p) == "Point(x=3, y=4)" and f"{Point(1)}" == "Point(x=1, y=0)"
assert p == Point(3, y=4) == (3, 4) and p != Point(4, 3) and p.flipped == Point(4, 3)
x, y = p
assert (x, y) == (3, 4) and list(p) == [3, 4] and 3 in p and 9 not in p and sum(p) == 7
assert p._fields == ("x", "y") == Point._fields and p._asdict() == {"x": 3, "y": 4}
assert p._replace(y=9) == Point(3, 9) and Point._make([7, 8]).y == 8
assert sorted([Point(2, 1), Point(1, 5), Point(1, 2)]) == [Point(1, 2), Point(1, 5), Point(2, 1)]
assert max(Point(2, 1), Point(1, 5)).x == 2 and p + (5,) == (3, 4, 5)
seen = {Point(1, 2): "a", Point(1, 3): "b"}
assert seen[Point(1, 3)] == "b" and len({Point(1), Point(1, 0)}) == 1
assert type(p).__name__ == "Point" and isinstance(p, Point) and Point.__doc__ == "A point."
row = Row("n", ["t"], p)
assert repr(row) == "Row(name='n', tags=['t'], at=Point(x=3, y=4))" and Row("m").tags == [] and row.at.y == 4
for name, tags, _ in [row, Row("k")]:
    assert name in "nk" and len(tags) <= 1


class Named(Point):
    def shown(self):
        return f"<{self.x},{self.y}>"


assert Named(1, 2).shown() == "<1,2>" and Named(5).norm() == 5.0
for bad in (lambda: Point(), lambda: Point(1, 2, 3), lambda: Point(**{"x": 1, "z": 3}), lambda: p._replace(q=1), lambda: p[5]):
    try:
        bad()
        assert False
    except (TypeError, ValueError, IndexError):
        pass
print("ok")
