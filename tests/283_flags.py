# Flag, IntFlag, StrEnum, class Color(str, Enum), class Code(int, Enum), _missing_
import json
from enum import Enum, Flag, IntEnum, IntFlag, StrEnum, auto


class Trait(Flag):
    NONE = 0
    TAKE = auto()
    LIGHT = auto()
    KEY = auto()
    BOTH = TAKE | LIGHT if False else 3


both = Trait.TAKE | Trait.LIGHT
assert Trait.KEY.value == 4 and both is Trait.BOTH
three = both | Trait.KEY
assert three.value == 7 and three is Trait(7)
assert str(Trait.TAKE) == "Trait.TAKE" and repr(Trait.TAKE) == "<Trait.TAKE: 1>"
assert str(Trait.TAKE | Trait.KEY) == "Trait.TAKE|KEY" and repr(Trait.TAKE | Trait.KEY) == "<Trait.TAKE|KEY: 5>"
assert Trait.TAKE in both and Trait.KEY not in both
assert both & Trait.TAKE and not both & Trait.KEY
assert (both & Trait.KEY) is Trait.NONE and (both ^ Trait.TAKE) is Trait.LIGHT
assert ~Trait.TAKE == Trait.LIGHT | Trait.KEY
assert list(Trait) == [Trait.TAKE, Trait.LIGHT, Trait.KEY] and len(Trait) == 3
assert list(both) == [Trait.TAKE, Trait.LIGHT] and len(both) == 2
assert {Trait.TAKE | Trait.KEY: 1}[Trait.KEY | Trait.TAKE] == 1
mine = Trait.NONE
mine |= Trait.KEY
assert mine is Trait.KEY
try:
    Trait(8)
    assert False
except ValueError as e:
    assert str(e) == "<flag 'Trait'> invalid value 8\n    given 0b0 1000\n  allowed 0b0 0111"
try:
    Trait.TAKE in 3
    assert False
except TypeError:
    pass


class Empty(Flag):
    A = 1
    B = 2


assert repr(Empty(0)) == "<Empty: 0>" and str(Empty(0)) == "Empty(0)" and not Empty.A & Empty.B


class Perm(IntFlag):
    R = 4
    W = 2
    X = 1


rw = Perm.R | Perm.W
assert rw == 6 and repr(rw) == "<Perm.R|W: 6>" and str(rw) == "6" and rw & 4 == 4
assert Perm.R in rw and Perm.X not in rw and isinstance(rw, int) and rw + 1 == 7
assert repr(Perm(0)) == "<Perm: 0>" and ~Perm.R == Perm.W | Perm.X
assert f"{rw:03b}" == "110"


class Color(str, Enum):
    RED = "red"
    BLUE = "blue"


assert Color.RED == "red" and "red" == Color.RED and Color.RED != "blue" and isinstance(Color.RED, str)
assert Color("blue") is Color.BLUE and str(Color.RED) == "Color.RED" and repr(Color.RED) == "<Color.RED: 'red'>"
assert Color.RED.upper() == "RED" and "a " + Color.RED == "a red" and len(Color.RED) == 3
assert json.dumps({"c": Color.RED}) == '{"c": "red"}'
assert {"red": 1}[Color.RED] == 1 and Color.RED in ("red", "x")
assert sorted([Color.RED, Color.BLUE]) == [Color.BLUE, Color.RED]


class Mode(StrEnum):
    FAST = auto()
    VERY_SLOW = auto()


assert Mode.VERY_SLOW == "very_slow" and f"{Mode.FAST}!" == "fast!" and str(Mode.FAST) == "fast"


class Code(int, Enum):
    OK = 200
    LOST = 404


assert Code.OK == 200 and Code.LOST > Code.OK and str(Code.OK) == "Code.OK" and Code(404) is Code.LOST
assert json.dumps([Code.OK]) == "[200]" and isinstance(Code.OK, int)


class Level(IntEnum):
    LOW = 1
    HIGH = 2

    @classmethod
    def _missing_(cls, value):
        return cls.HIGH if value == "max" else None


assert Level("max") is Level.HIGH
try:
    Level(9)
    assert False
except ValueError as e:
    assert str(e) == "9 is not a valid Level"


class Tens(Enum):
    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return (count + 1) * 10

    A = auto()
    B = auto()


assert [t.value for t in Tens] == [10, 20]
print("ok")
