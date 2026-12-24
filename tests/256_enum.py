# enum: members with a name and a value, one object for each, in the order they were written.
from enum import Enum, IntEnum, auto, unique
import copy


class Kind(Enum):
    NUM = auto()
    NAME = auto()
    END = 7
    LAST = auto()
    OP = "op"
    STOP = 7  # another name for END

    def is_end(self):
        return self is Kind.END

    @classmethod
    def first(cls):
        return Kind.NUM


assert Kind.NUM is Kind.NUM and Kind.NUM != Kind.NAME and Kind.NUM == Kind.first()
assert [k.name for k in Kind] == ["NUM", "NAME", "END", "LAST", "OP"]
assert [k.value for k in Kind] == [1, 2, 7, 8, "op"]
assert Kind.STOP is Kind.END and Kind.STOP.name == "END" and Kind.END.is_end() and not Kind.OP.is_end()
assert str(Kind.NUM) == "Kind.NUM" and repr(Kind.OP) == "<Kind.OP: 'op'>" and f"{Kind.END}" == "Kind.END"
assert Kind(7) is Kind.END and Kind("op") is Kind.OP and Kind["NAME"] is Kind.NAME and Kind(Kind.OP) is Kind.OP
assert len(Kind) == 5 and list(Kind)[0] is Kind.NUM and Kind.OP in Kind
assert isinstance(Kind.OP, Kind) and type(Kind.OP) is Kind and type(Kind.OP).__name__ == "Kind"
assert {Kind.NUM: "n", Kind.OP: "o"}[Kind.OP] == "o" and Kind.END in {Kind.END, Kind.NUM}
assert list(Kind.__members__) == ["NUM", "NAME", "END", "LAST", "OP", "STOP"]
assert copy.deepcopy([Kind.OP])[0] is Kind.OP and copy.copy(Kind.OP) is Kind.OP
assert sorted(Kind, key=lambda k: str(k.value))[0] is Kind.NUM

for bad in (lambda: Kind(99), lambda: Kind("x"), lambda: Kind["FOO"]):
    try:
        bad()
        assert False
    except ValueError as e:
        assert str(e) in ("99 is not a valid Kind", "'x' is not a valid Kind")
    except KeyError as e:
        assert str(e) == "'FOO'"


class Planet(Enum):
    MERCURY = (3.303e+23, 2.4397e6)
    EARTH = (5.976e+24, 6.37814e6)

    def __init__(self, mass, radius):
        self.mass = mass
        self.radius = radius

    @property
    def gravity(self):
        return 6.67300E-11 * self.mass / (self.radius * self.radius)


assert Planet.EARTH.mass == 5.976e+24 and round(Planet.EARTH.gravity, 2) == 9.8
assert max(Planet, key=lambda p: p.radius) is Planet.EARTH


class Level(IntEnum):
    LOW = 1
    MID = 5
    HIGH = 10


assert Level.LOW < Level.HIGH and Level.MID == 5 and Level.HIGH + 1 == 11 and 2 * Level.MID == 10
assert max(Level) is Level.HIGH and sorted([Level.HIGH, Level.LOW])[0] is Level.LOW and int(Level.MID) == 5
assert str(Level.MID) == "5" and "%d" % Level.MID == "5" and repr(Level.MID) == "<Level.MID: 5>"
assert ["a", "b", "c"][Level.LOW] == "b" and {5: "x"}[Level.MID] == "x"


def name_of(k):
    match k:
        case Kind.NUM:
            return "num"
        case Kind.OP | Kind.END:
            return "op or end"
        case _:
            return "other"


assert [name_of(k) for k in Kind] == ["num", "other", "op or end", "other", "op or end"]

try:
    @unique
    class Twice(Enum):
        A = 1
        B = 1
    assert False
except ValueError as e:
    assert str(e) == "duplicate values found in <enum 'Twice'>: B -> A"


def local_enum():
    class Side(Enum):
        LEFT = -1
        RIGHT = 1
    return [s.value for s in Side], Side(-1).name


assert local_enum() == ([-1, 1], "LEFT")
print("ok")
