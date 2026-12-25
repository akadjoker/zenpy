# @area.register with the type taken from the annotation; `_` as the name of a function; "s" * a bool
from functools import singledispatch


class Shape:
    pass


class Square(Shape):
    side = 2


@singledispatch
def area(x):
    return "?"


@area.register
def _(x: int):
    return x


@area.register
def _(x: Square, scale=1):
    return x.side ** 2 * scale


@area.register(list)
@area.register(tuple)
def _(xs):
    return [area(x) for x in xs]


@area.register
def text(x: str) -> str:
    return "text " + x


assert area(3) == 3
assert area(Square()) == 4
assert area(Square(), scale=3) == 12
assert area(Shape()) == "?"
assert area([1, (2, "a")]) == [1, [2, "text a"]]
assert text("b") == "text b"


# a register() of the script's own is only a decorator: its annotation is left alone
class Registry:
    def __init__(self):
        self.names = []

    def register(self, f):
        self.names.append(f.__name__)
        return f


commands = Registry()


@commands.register
def run(n: "SomeTypeOfLater"):
    return n * 2


@commands.register
def stop(n: int):
    return -n


assert commands.names == ["run", "stop"]
assert run(4) == 8 and stop(1) == -1


def _(message):
    return message.upper()


assert _("hi") == "HI"


class Language:
    def _(self, text):
        return "<" + text + ">"

    def hello(self):
        return self._("hello")


assert Language().hello() == "<hello>"

for n in (1, 2):
    assert "item" + "s" * (n != 1) == ("item" if n == 1 else "items")
word = "ab"
twice = True * word
twice += "c"
assert word == "ab" and twice == "abc"
assert word * False == "" and [1] * True == [1]
print("ok")
