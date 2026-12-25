# typing (and collections.abc): names for annotations, which zenpy reads and drops. They only have to exist, to take
# their [...] and to be joined with `|` when an alias is written with them.
TYPE_CHECKING = False


class _Form:
    def __getitem__(self, item):
        return self

    def __or__(self, other):
        return self

    def __ror__(self, other):
        return self


_form = _Form()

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
Callable = _form
Literal = _form
Final = _form
ClassVar = _form
Annotated = _form
Iterable = _form
Iterator = _form
Generator = _form
Sequence = _form
MutableSequence = _form
Mapping = _form
MutableMapping = _form
MutableSet = _form
Collection = _form
Container = _form
Hashable = _form
Sized = _form
Reversible = _form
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
