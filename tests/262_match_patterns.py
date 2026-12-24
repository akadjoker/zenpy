# match: sequences with a star, dicts, classes, `as`, guards, None/True by identity
from dataclasses import dataclass
from enum import Enum


class Color(Enum):
    RED = 1
    BLUE = 2


@dataclass
class Point:
    x: int
    y: int = 0


@dataclass
class Line:
    start: Point
    end: Point


class Box:
    __match_args__ = ("w", "h")

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.tag = "box"

    @property
    def area(self):
        return self.w * self.h


def look(v):
    match v:
        case None:
            return "none"
        case True | False as b:
            return f"bool {b}"
        case Color.RED:
            return "red"
        case Color():
            return "a colour"
        case 0 | 1:
            return "small"
        case int(n) if n < 0:
            return f"negative {n}"
        case int() | float():
            return "number"
        case "":
            return "empty text"
        case str() as s:
            return "text " + s
        case []:
            return "empty list"
        case [x]:
            return f"one {x}"
        case ["move", x, y]:
            return f"move {x} {y}"
        case ["say", *words]:
            return "say " + "-".join(words)
        case [first, *_, last] if first == last:
            return f"around {first}"
        case [[a, b], *rest]:
            return f"pair {a} {b} and {rest}"
        case [_, _]:
            return "two"
        case [*_]:
            return "a list"
        case {"type": "circle", "r": r}:
            return f"circle {r}"
        case {"type": "poly", "points": [p, *more], **rest}:
            return f"poly {p} +{len(more)} {rest}"
        case {"type": other}:
            return f"type {other}"
        case {}:
            return "a dict"
        case Line(Point(x=0, y=0), Point(x, y)):
            return f"from the origin to {x},{y}"
        case Line(start=s, end=Point() as e):
            return f"{s.x} to {e.x}"
        case Point(0, y):
            return f"on y at {y}"
        case Point(x=px):
            return f"point {px}"
        case Box(w, h, area=big) if big > 50:
            return f"big {w}x{h}"
        case Box(tag="box", w=1 | 2 as w):
            return f"thin {w}"
        case Box():
            return "box"
        case _:
            return "?"


things = [
    None, True, False, 0, 1, -7, 5, 2.5, "", "hey", [], [4], ["move", 1, 2], ["say", "a", "b", "c"], ["say"],
    [1, 2, 3, 1], [[1, 2], 3, 4], [1, 2], [1, 2, 3], {"type": "circle", "r": 3, "z": 1},
    {"type": "poly", "points": [1, 2, 3], "k": 5}, {"type": 9}, {}, {"a": 1}, Color.RED, Color.BLUE,
    Line(Point(0, 0), Point(3, 4)), Line(Point(1), Point(5)), Point(0, 8), Point(6, 1), Box(10, 10), Box(2, 3),
    Box(9, 1), len,
]
out = [look(t) for t in things]


def open_sequence(command):
    match command.split():
        case "go", ("north" | "south") as way:
            return "walk " + way
        case "take", *items:
            return items
        case _, _:
            return "two words"
    return None


out += [open_sequence(c) for c in ("go north", "go up", "take a b", "take", "x")]
match (3, 4):
    case 3, y:
        out.append(y)
try:
    match Point(1, 2):
        case Point(1, 2, 3):
            pass
except TypeError as e:
    out.append(str(e))
total = 0
for item in [("add", 2), ("mul", 5), ("add", 1), ("nop",)]:
    match item:
        case ("add", n):
            total += n
        case ("mul", n):
            total *= n
out.append(total)
assert out == [
    'none',
    'bool True',
    'bool False',
    'small',
    'small',
    'negative -7',
    'number',
    'number',
    'empty text',
    'text hey',
    'empty list',
    'one 4',
    'move 1 2',
    'say a-b-c',
    'one say',
    'around 1',
    'pair 1 2 and [3, 4]',
    'two',
    'a list',
    'circle 3',
    "poly 1 +2 {'k': 5}",
    'type 9',
    'a dict',
    'a dict',
    'red',
    'a colour',
    'from the origin to 3,4',
    '1 to 5',
    'on y at 8',
    'point 6',
    'big 10x10',
    'thin 2',
    'box',
    '?',
    'walk north',
    'two words',
    ['a', 'b'],
    [],
    None,
    4,
    'Point() accepts 2 positional sub-patterns (3 given)',
    11,
]
print("ok")
