# typing (and collections.abc): names for annotations, which zenpy reads and drops. They only have to exist, to take
# their [...] and to be joined with `|` when an alias is written with them.
TYPE_CHECKING = False



# --- collections.abc. isinstance(x, Mapping) asks what x can do (follows_protocol in builtin_base.cpp) of the classes with a
# __protocol__ of their own; a class made from one of them takes its methods.

class Iterable:
    def __protocol__(self):
        pass


class Iterator:
    def __protocol__(self):
        pass

    def __iter__(self):
        return self


class Generator:
    def __protocol__(self):
        pass


class Reversible:
    def __protocol__(self):
        pass


class Sized:
    def __protocol__(self):
        pass


class Container:
    def __protocol__(self):
        pass


class Collection:
    def __protocol__(self):
        pass


class Hashable:
    def __protocol__(self):
        pass


class Callable:
    def __protocol__(self):
        pass


class Sequence:
    def __protocol__(self):
        pass

    def __iter__(self):
        for i in range(len(self)):
            yield self[i]

    def __reversed__(self):
        for i in range(len(self) - 1, -1, -1):
            yield self[i]

    def __contains__(self, value):
        for item in self:
            if item is value or item == value:
                return True
        return False

    def index(self, value, start=0, stop=None):
        for i in range(start, len(self) if stop is None else min(stop, len(self))):
            if self[i] is value or self[i] == value:
                return i
        raise ValueError

    def count(self, value):
        return sum([1 for item in self if item is value or item == value])


class MutableSequence(Sequence):
    def __protocol__(self):
        pass

    def append(self, value):
        self.insert(len(self), value)

    def extend(self, values):
        for value in list(values):
            self.append(value)

    def pop(self, index=-1):
        value = self[index]
        del self[index]
        return value

    def remove(self, value):
        del self[self.index(value)]

    def clear(self):
        while len(self):
            self.pop()

    def reverse(self):
        n = len(self)
        for i in range(n // 2):
            self[i], self[n - i - 1] = self[n - i - 1], self[i]

    def __iadd__(self, values):
        self.extend(values)
        return self


class Mapping:
    def __protocol__(self):
        pass

    def __contains__(self, key):
        try:
            self[key]
        except KeyError:
            return False
        return True

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def keys(self):
        return list(self)

    def values(self):
        return [self[key] for key in self]

    def items(self):
        return [(key, self[key]) for key in self]

    def __eq__(self, other):
        return isinstance(other, Mapping) and dict(self.items()) == dict(other.items())


class MutableMapping(Mapping):
    def __protocol__(self):
        pass

    def pop(self, key, *default):
        if default and key not in self:
            return default[0]
        value = self[key]
        del self[key]
        return value

    def popitem(self):
        for key in self:
            return key, self.pop(key)
        raise KeyError("popitem(): mapping is empty")

    def clear(self):
        for key in list(self):
            del self[key]

    def update(self, other=(), **more):
        pairs = other.items() if isinstance(other, Mapping) else other
        for key, value in pairs:
            self[key] = value
        for key in more:
            self[key] = more[key]

    def setdefault(self, key, default=None):
        if key not in self:
            self[key] = default
        return self[key]


class MutableSet:
    def __protocol__(self):
        pass

    def remove(self, value):
        if value not in self:
            raise KeyError(value)
        self.discard(value)

    def pop(self):
        for value in self:
            self.discard(value)
            return value
        raise KeyError("pop from an empty set")

    def clear(self):
        for value in list(self):
            self.discard(value)

    def __ior__(self, other):
        for value in other:
            self.add(value)
        return self


class ellipsis:     # Optional, Any, Union...: the VM lets an instance of a class of this name stand in list[...]
    def __getitem__(self, item):
        return self

    def __or__(self, other):
        return self

    def __ror__(self, other):
        return self


_form = ellipsis()

List = list
Dict = dict
Set = set
FrozenSet = frozenset
Tuple = tuple
Type = type
DefaultDict = dict
OrderedDict = dict

Any = _form
Optional = _form
Union = _form
Literal = _form
Final = _form
ClassVar = _form
Annotated = _form
Awaitable = _form
Coroutine = _form
Counter = _form
Deque = _form
NoReturn = _form
Never = _form
Self = _form
TypeAlias = _form
Text = str
AnyStr = str
Generic = object
Protocol = object
NotRequired = _form
Required = _form
Concatenate = _form
Unpack = _form
LiteralString = str


class TypedDict:
    def __new__(cls, *args, **keys):        # class Options(TypedDict): Options(a=1) is a dict
        return dict(*args, **keys)


class NamedTuple:
    # `class P(NamedTuple): x: int; y: int = 0`: the compiler writes __init__ and _fields into P
    def __init__(self, *args):
        raise TypeError("write `class P(NamedTuple):` with its fields, or use collections.namedtuple")

    def _values(self):
        return tuple([getattr(self, name) for name in self._fields])

    @classmethod
    def _make(cls, iterable):
        return cls(*iterable)

    def _asdict(self):
        return {name: getattr(self, name) for name in self._fields}

    def _replace(self, **changes):
        wrong = [name for name in changes if name not in self._fields]
        if wrong:
            raise ValueError("Got unexpected field names: " + repr(wrong))
        fields = self._asdict()
        fields.update(changes)
        return type(self)(**fields)

    def __len__(self):
        return len(self._fields)

    def __iter__(self):
        return iter(self._values())

    def __getitem__(self, i):
        return self._values()[i]

    def __contains__(self, value):
        return value in self._values()

    def __eq__(self, other):
        return (isinstance(other, tuple) or hasattr(other, "_fields")) and self._values() == tuple(other)

    def __lt__(self, other):
        return self._values() < tuple(other)

    def __le__(self, other):
        return self._values() <= tuple(other)

    def __gt__(self, other):
        return self._values() > tuple(other)

    def __ge__(self, other):
        return self._values() >= tuple(other)

    def __hash__(self):
        return hash(self._values())

    def __add__(self, other):
        return self._values() + tuple(other)

    def __repr__(self):
        return type(self).__name__ + "(" + ", ".join([name + "=" + repr(getattr(self, name)) for name in self._fields]) + ")"


def TypeVar(name, *constraints, **options):
    return object


def NewType(name, base):
    return base


def cast(kind, value):
    return value


def overload(function):
    return function


def final(thing):
    return thing


def override(function):
    return function


def runtime_checkable(thing):
    return thing


def no_type_check(function):
    return function
