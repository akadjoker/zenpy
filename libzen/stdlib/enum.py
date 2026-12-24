# enum: Enum, IntEnum, auto, unique. The end of the class statement (VM::finish_enum) turns each value of the class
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


def _number(x):
    return x.value if isinstance(x, IntEnum) else x


class IntEnum(Enum):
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

    def __ne__(self, other):
        return self.value != _number(other)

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


def unique(cls):
    twice = [name + " -> " + member.name for name, member in cls.__members__.items() if name != member.name]
    if twice:
        raise ValueError("duplicate values found in <enum '" + cls.__name__ + "'>: " + ", ".join(twice))
    return cls
