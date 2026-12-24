# obj.__dict__, obj.__doc__, private names and `raise ... from ...`. Expected values from CPython.

said = []


def say(*parts):
    said.append(" ".join([str(p) for p in parts]))

class Point:
    """A point."""

    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.__secret = 42

    def secret(self):
        return self.__secret


p = Point(1, 2)
say(p.__doc__, Point.__doc__, Point.__name__, p.__class__.__name__)
say(p._Point__secret, p.secret())


class Bag:
    def __init__(self, **values):
        self.__dict__.update(values)

    def __repr__(self):
        return "Bag(" + ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items()) + ")"


b = Bag(a=1, b="two")
say(b, b.a, b.b)
b.__dict__["c"] = 3
say(b.c, sorted(b.__dict__), len(b.__dict__), "a" in b.__dict__)
b.__dict__.update({"a": 10})
say(b, vars(b) == b.__dict__, getattr(b, "__class__") is Bag)


class LoadError(Exception):
    pass


def load(text):
    try:
        return int(text)
    except ValueError as e:
        raise LoadError("bad: " + text) from e


try:
    load("zz")
except LoadError as e:
    say(e, type(e.__cause__).__name__, e.__cause__)

try:
    raise LoadError("alone")
except LoadError as e:
    say(e, e.__cause__)

try:
    raise LoadError("hidden") from None
except LoadError as e:
    say(e, e.__cause__)

expected = [
    "A point. A point. Point Point",
    "42 42",
    "Bag(a=1, b='two') 1 two",
    "3 ['a', 'b', 'c'] 3 True",
    "Bag(a=10, b='two', c=3) True True",
    "bad: zz ValueError invalid literal for int() with base 10: 'zz'",
    "alone None",
    "hidden None",
]
for i, line in enumerate(expected):
    assert said[i] == line, f"{i}: {said[i]!r}, not {line!r}"
assert len(said) == len(expected)
print("ok")
