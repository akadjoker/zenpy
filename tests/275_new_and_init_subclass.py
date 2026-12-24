# __new__ (a singleton, a cache, another type back) and __init_subclass__. Expected values from CPython.
class Single:
    _one = None

    def __new__(cls, *args):
        if cls._one is None:
            cls._one = super().__new__(cls)
            cls._one.made = 0
        return cls._one

    def __init__(self, value=0):
        self.value = value
        self.made += 1


a = Single(1)
b = Single(2)
assert a is b and a.value == 2 and a.made == 2 and isinstance(a, Single) and type(a) is Single


class Interned:
    cache = {}

    def __new__(cls, name):
        if name in cls.cache:
            return cls.cache[name]
        self = object.__new__(cls)
        self.name = name
        cls.cache[name] = self
        return self


assert Interned("x") is Interned("x") and Interned("x") is not Interned("y") and Interned("y").name == "y"
assert [i.name for i in map(Interned, ["p", "q"])] == ["p", "q"] and len(Interned.cache) == 4


class Number:
    def __new__(cls, text):
        return int(text)

    def __init__(self, text):
        raise RuntimeError("not reached")


assert Number("12") == 12


class Shape:
    kinds = []

    def __new__(cls, *sides):
        if cls is Shape:
            return Square(*sides) if len(sides) == 1 else Rect(*sides)
        return super().__new__(cls)

    def __init_subclass__(cls):
        super().__init_subclass__()
        Shape.kinds.append(cls.__name__)


class Square(Shape):
    def __init__(self, side):
        self.side = side


class Rect(Shape):
    def __init__(self, w, h):
        self.w, self.h = w, h


class Cube(Square):
    def __new__(cls, side):
        self = super().__new__(cls, side)
        self.volume = side ** 3
        return self


assert Shape.kinds == ["Square", "Rect", "Cube"]
assert Shape(2).side == 2 and Shape(2, 3).h == 3 and Cube(3).volume == 27 and Cube(3).side == 3
shapes = [Shape(n) for n in range(300)]
assert shapes[299].side == 299 and shapes[0].side == 0


class Registry:
    known = {}

    def __init_subclass__(cls):
        cls.known[cls.__name__.lower()] = cls


class Csv(Registry):
    ext = "csv"


assert Registry.known["csv"].ext == "csv" and Registry.known["csv"]() is not None


class Bad:
    def __new__(cls):
        raise ValueError("no instances")


try:
    Bad()
    assert False
except ValueError as e:
    assert str(e) == "no instances"
try:
    object.__new__(5)
    assert False
except TypeError as e:
    assert str(e) == "object.__new__(X): X is not a type object (int)"
print("ok")
