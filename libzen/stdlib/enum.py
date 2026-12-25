# enum: Enum, IntEnum, StrEnum, Flag, IntFlag, auto, unique. The end of the class statement (VM::finish_enum) turns each value of the class
# body into the member that carries it; Color(2), Color["RED"], len(Color) and `for c in Color` are the VM's too.


class auto:
    def __enum_auto__(self):
        pass


class Enum:
    name = None
    value = None

    def __enum__(self):
        pass

    def __str__(self):
        return type(self).__name__ + "." + self.name

    def __repr__(self):
        return "<" + type(self).__name__ + "." + self.name + ": " + repr(self.value) + ">"

    def __format__(self, spec):
        return format(str(self), spec)

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

    @property
    def _name_(self):
        return self.name

    @property
    def _value_(self):
        return self.value


def _number(x):
    return x.value if isinstance(x, IntEnum) else x


class IntEnum(Enum):
    def __as_int__(self):       # isinstance(x, int) and json look for it
        return self.value

    def __str__(self):
        return str(self.value)

    def __format__(self, spec):
        return format(self.value, spec)

    def __int__(self):
        return self.value

    def __index__(self):
        return self.value

    def __float__(self):
        return float(self.value)

    def __bool__(self):
        return self.value != 0

    def __hash__(self):
        return hash(self.value)

    def __eq__(self, other):
        return self.value == _number(other)

    def __lt__(self, other):
        return self.value < _number(other)

    def __le__(self, other):
        return self.value <= _number(other)

    def __gt__(self, other):
        return self.value > _number(other)

    def __ge__(self, other):
        return self.value >= _number(other)

    def __neg__(self):
        return -self.value

    def __add__(self, other):
        return self.value + _number(other)

    def __radd__(self, other):
        return other + self.value

    def __sub__(self, other):
        return self.value - _number(other)

    def __rsub__(self, other):
        return other - self.value

    def __mul__(self, other):
        return self.value * _number(other)

    def __rmul__(self, other):
        return other * self.value

    def __truediv__(self, other):
        return self.value / _number(other)

    def __floordiv__(self, other):
        return self.value // _number(other)

    def __mod__(self, other):
        return self.value % _number(other)

    def __and__(self, other):
        return self.value & _number(other)

    def __rand__(self, other):
        return other & self.value

    def __or__(self, other):
        return self.value | _number(other)

    def __ror__(self, other):
        return other | self.value

    def __xor__(self, other):
        return self.value ^ _number(other)

    def __lshift__(self, other):
        return self.value << _number(other)

    def __rlshift__(self, other):
        return other << self.value

    def __rshift__(self, other):
        return self.value >> _number(other)


# class Status(int, Enum): the compiler takes this class for the two. The text is the name, as for Enum.
class _IntMixin(IntEnum):
    def __str__(self):
        return type(self).__name__ + "." + self.name

    def __format__(self, spec):
        return format(str(self), spec)


def _text(x):
    return x.value if isinstance(x, _StrMixin) else x


# class Color(str, Enum)
class _StrMixin(Enum):
    def __init__(self, value, *more):
        if not isinstance(value, str):
            raise TypeError(repr(value) + " is not a string")

    def __as_str__(self):
        return self.value

    def __getattr__(self, name):    # Color.RED.upper()
        return getattr(self.value, name)

    def __hash__(self):
        return hash(self.value)

    def __eq__(self, other):
        return self.value == _text(other)

    def __lt__(self, other):
        return self.value < _text(other)

    def __le__(self, other):
        return self.value <= _text(other)

    def __gt__(self, other):
        return self.value > _text(other)

    def __ge__(self, other):
        return self.value >= _text(other)

    def __len__(self):
        return len(self.value)

    def __iter__(self):
        return iter(self.value)

    def __contains__(self, part):
        return _text(part) in self.value

    def __getitem__(self, at):
        return self.value[at]

    def __add__(self, other):
        return self.value + _text(other)

    def __radd__(self, other):
        return other + self.value

    def __mul__(self, n):
        return self.value * n

    def __rmul__(self, n):
        return self.value * n

    def __mod__(self, args):
        return self.value % args


class StrEnum(_StrMixin):
    def __str__(self):
        return self.value

    def __format__(self, spec):
        return format(self.value, spec)

    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return name.lower()


def _next_bit(name, start, count, last_values):
    return 1 << max(last_values).bit_length() if last_values else start


def _bits(num, width):
    ceiling = 1 << num.bit_length()
    if num >= 0:
        s = "0b0" + bin(num + ceiling)[3:]
    else:
        s = bin(~num ^ (ceiling - 1) + ceiling)
    sign = s[:3]
    digits = s[3:]
    if len(digits) < width:
        digits = (sign[-1] * width + digits)[-width:]
    return sign + " " + digits


_composites = {}    # class -> {value: the member made for it}


# Trait(3), and what the operators give: the one member that stands for several. keep: IntFlag, any bit will do.
def _composite(cls, value, keep):
    if not isinstance(value, int):
        raise ValueError(repr(value) + " is not a valid " + cls.__name__)
    made = _composites.setdefault(cls, {})
    if value in made:
        return made[value]
    members = [m for name, m in cls.__members__.items() if m.name == name]
    mask = 0
    singles = 0
    for m in members:
        mask |= m.value
        if m.value > 0 and m.value & (m.value - 1) == 0:
            singles |= m.value
    all_bits = (1 << mask.bit_length()) - 1
    asked = value
    if value < ~all_bits or value > all_bits or value & (all_bits ^ mask):
        if not keep:
            width = max(value.bit_length(), mask.bit_length())
            raise ValueError(f"<flag '{cls.__name__}'> invalid value {value}\n    given {_bits(value, width)}\n"
                             f"  allowed {_bits(mask, width)}")
        if value < 0:
            value += max(all_bits + 1, 1 << value.bit_length())
    if value < 0:
        value += all_bits + 1
    for m in members:
        if m.value == value:
            made[asked] = m
            return m
    if value != asked and value in made:
        made[asked] = made[value]
        return made[value]
    parts = [m for m in members if m.value & singles & value and m.value & (m.value - 1) == 0]
    combined = value & singles
    if value & ~singles:
        for m in members:
            if m not in parts and m.value and m.value & value == m.value:
                parts.append(m)
                combined |= m.value
    name = "|".join([m.name for m in parts]) if parts else None
    if name and value != combined:
        if not keep:
            raise ValueError(f"<flag '{cls.__name__}'>: no members with value {value ^ combined}")
        name += "|" + str(value ^ combined)
    one = object.__new__(cls)
    one.name = name
    one.value = value
    made[asked] = one
    made[value] = one
    return one


def _flag_value(cls, other):
    if type(other) is not cls:
        return None
    return other.value


class Flag(Enum):
    def __flag__(self):         # list(Trait) and len(Trait) leave out the members of no bit or of several
        pass

    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return _next_bit(name, start, count, last_values)

    @classmethod
    def _missing_(cls, value):
        return _composite(cls, value, False)

    def __str__(self):
        cls = type(self).__name__
        return f"{cls}({self.value})" if self.name is None else cls + "." + self.name

    def __repr__(self):
        cls = type(self).__name__
        return f"<{cls}: {self.value}>" if self.name is None else f"<{cls}.{self.name}: {self.value}>"

    def __bool__(self):
        return self.value != 0

    def __len__(self):
        return bin(self.value).count("1")

    def __iter__(self):
        value = self.value
        return iter([m for m in type(self) if m.value & value])

    def __contains__(self, other):
        value = _flag_value(type(self), other)
        if value is None:
            kind = type(other)
            raise TypeError("unsupported operand type(s) for 'in': "
                            + repr(kind if isinstance(kind, str) else kind.__name__) + " and " + repr(type(self).__name__))
        return value & self.value == value

    def __or__(self, other):
        value = _flag_value(type(self), other)
        return NotImplemented if value is None else type(self)(self.value | value)

    def __and__(self, other):
        value = _flag_value(type(self), other)
        return NotImplemented if value is None else type(self)(self.value & value)

    def __xor__(self, other):
        value = _flag_value(type(self), other)
        return NotImplemented if value is None else type(self)(self.value ^ value)

    def __invert__(self):
        value = 0
        for m in type(self):
            if not m.value & self.value:
                value |= m.value
        return type(self)(value)


class IntFlag(IntEnum):
    def __flag__(self):
        pass

    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return _next_bit(name, start, count, last_values)

    @classmethod
    def _missing_(cls, value):
        return _composite(cls, value, True)

    def __repr__(self):
        cls = type(self).__name__
        return f"<{cls}: {self.value}>" if self.name is None else f"<{cls}.{self.name}: {self.value}>"

    def __len__(self):
        return bin(self.value).count("1")

    def __iter__(self):
        value = self.value
        return iter([m for m in type(self) if m.value & value])

    def __contains__(self, other):
        return other.value & self.value == other.value

    def __or__(self, other):
        return type(self)(self.value | _number(other))

    def __ror__(self, other):
        return type(self)(other | self.value)

    def __and__(self, other):
        return type(self)(self.value & _number(other))

    def __rand__(self, other):
        return type(self)(other & self.value)

    def __xor__(self, other):
        return type(self)(self.value ^ _number(other))

    def __rxor__(self, other):
        return type(self)(other ^ self.value)

    def __invert__(self):
        return type(self)(~self.value)


class StrEnum(Enum):
    def __init__(self, value):
        if isinstance(value, int):      # auto()
            self.value = self.name.lower()

    def __str__(self):
        return self.value

    def __format__(self, spec):
        return format(self.value, spec)

    def __hash__(self):
        return hash(self.value)

    def __eq__(self, other):
        return self.value == (other.value if isinstance(other, StrEnum) else other)

    def __lt__(self, other):
        return self.value < str(other)

    def __len__(self):
        return len(self.value)

    def __iter__(self):
        return iter(self.value)

    def __contains__(self, text):
        return text in self.value

    def __add__(self, other):
        return self.value + str(other)

    def __radd__(self, other):
        return other + self.value

    def upper(self):
        return self.value.upper()

    def lower(self):
        return self.value.lower()

    def startswith(self, start):
        return self.value.startswith(start)

    def split(self, sep=None):
        return self.value.split(sep)


def unique(cls):
    twice = [name + " -> " + member.name for name, member in cls.__members__.items() if name != member.name]
    if twice:
        raise ValueError("duplicate values found in <enum '" + cls.__name__ + "'>: " + ", ".join(twice))
    return cls
