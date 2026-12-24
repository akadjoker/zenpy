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
