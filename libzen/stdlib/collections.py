# collections: Counter, defaultdict, OrderedDict, namedtuple, ChainMap, and the deque of the native module _collections.
# They are classes over a dict, not dict subclasses: see docs/zenpy_collections.md.

try:
    from _collections import deque
except ImportError:  # a host that did not register it
    pass

_missing = ["<missing>"]


def _is_mapping(obj):
    return isinstance(obj, dict) or (hasattr(obj, "keys") and hasattr(obj, "items"))


def _plain(obj):
    if isinstance(obj, (Counter, defaultdict, OrderedDict)):
        return obj._d
    return obj


# What every dict-like class here shares. The values are in self._d.
class _Mapping:
    def __as_dict__(self):      # isinstance(x, dict), {**x}, f(**x) and json look for it
        return self._d

    def __getitem__(self, key):
        if key not in self._d:
            raise KeyError(key)
        return self._d[key]

    def __setitem__(self, key, value):
        self._d[key] = value

    def __contains__(self, key):
        return key in self._d

    def __len__(self):
        return len(self._d)

    def __iter__(self):
        return iter(self._d)

    def __reversed__(self):
        return reversed(list(self._d))

    def get(self, key, default=None):
        return self._d.get(key, default)

    def keys(self):
        return self._d.keys()

    def values(self):
        return self._d.values()

    def items(self):
        return self._d.items()

    def pop(self, key, default=_missing):
        if key in self._d:
            value = self._d[key]
            del self._d[key]
            return value
        if default is _missing:
            raise KeyError(key)
        return default

    def setdefault(self, key, default=None):
        if key not in self._d:
            self._d[key] = default
        return self._d[key]

    def clear(self):
        self._d.clear()

    def __eq__(self, other):
        if isinstance(other, _Mapping):
            other = other._d
        return isinstance(other, dict) and self._d == other


# ---------------------------------------------------------------- Counter

def _count_of(item):
    return item[1]


class Counter(_Mapping):
    def __init__(self, iterable=None, **kwds):
        self._d = {}
        self.update(iterable, **kwds)

    def __getitem__(self, key):
        return self._d.get(key, 0)

    def __delitem__(self, key):
        if key in self._d:
            del self._d[key]

    def update(self, iterable=None, **kwds):
        d = self._d
        if iterable is not None:
            if _is_mapping(iterable):
                empty = len(d) == 0
                for key, count in iterable.items():
                    d[key] = count if empty else count + d.get(key, 0)
            else:
                for key in iterable:
                    d[key] = d.get(key, 0) + 1
        if kwds:
            self.update(kwds)

    def subtract(self, iterable=None, **kwds):
        d = self._d
        if iterable is not None:
            if _is_mapping(iterable):
                for key, count in iterable.items():
                    d[key] = d.get(key, 0) - count
            else:
                for key in iterable:
                    d[key] = d.get(key, 0) - 1
        if kwds:
            self.subtract(kwds)

    def most_common(self, n=None):
        ordered = sorted(self._d.items(), key=_count_of, reverse=True)
        if n is None:
            return ordered
        if n <= 0:
            return []
        return ordered[:n]

    def elements(self):
        for key, count in self._d.items():
            for i in range(count):
                yield key

    def total(self):
        return sum(self._d.values())

    def copy(self):
        return type(self)(self)

    def _need_counter(self, other, sign):
        if not isinstance(other, Counter):
            kind = type(other)
            if not isinstance(kind, str):
                kind = kind.__name__
            raise TypeError("unsupported operand type(s) for " + sign + ": 'Counter' and '"
                            + kind + "'")

    def __add__(self, other):
        self._need_counter(other, "+")
        result = Counter()
        for key, count in self._d.items():
            total = count + other[key]
            if total > 0:
                result._d[key] = total
        for key, count in other._d.items():
            if key not in self._d and count > 0:
                result._d[key] = count
        return result

    def __sub__(self, other):
        self._need_counter(other, "-")
        result = Counter()
        for key, count in self._d.items():
            left = count - other[key]
            if left > 0:
                result._d[key] = left
        for key, count in other._d.items():
            if key not in self._d and count < 0:
                result._d[key] = 0 - count
        return result

    def __and__(self, other):
        self._need_counter(other, "&")
        result = Counter()
        for key, count in self._d.items():
            least = min(count, other[key])
            if least > 0:
                result._d[key] = least
        return result

    def __or__(self, other):
        self._need_counter(other, "|")
        result = Counter()
        for key, count in self._d.items():
            most = max(count, other[key])
            if most > 0:
                result._d[key] = most
        for key, count in other._d.items():
            if key not in self._d and count > 0:
                result._d[key] = count
        return result

    def __pos__(self):
        return self + Counter()

    def __neg__(self):
        return Counter() - self

    def __eq__(self, other):
        if isinstance(other, Counter):
            for key in self._d:
                if self[key] != other[key]:
                    return False
            for key in other._d:
                if self[key] != other[key]:
                    return False
            return True
        return _Mapping.__eq__(self, other)

    def __le__(self, other):
        self._need_counter(other, "<=")
        for key in self._d:
            if self[key] > other[key]:
                return False
        for key in other._d:
            if self[key] > other[key]:
                return False
        return True

    def __lt__(self, other):
        self._need_counter(other, "<")
        return self.__le__(other) and not self.__eq__(other)

    def __ge__(self, other):
        self._need_counter(other, ">=")
        return other.__le__(self)

    def __gt__(self, other):
        self._need_counter(other, ">")
        return other.__lt__(self)

    def __repr__(self):
        name = type(self).__name__
        if not self._d:
            return name + "()"
        try:
            items = self.most_common()
        except TypeError:
            items = self._d.items()
        parts = [repr(k) + ": " + repr(v) for k, v in items]
        return name + "({" + ", ".join(parts) + "})"


# ---------------------------------------------------------------- defaultdict

def _factory_repr(factory):
    if factory is None:
        return "None"
    builtin = [list, int, dict, set, str, float]
    names = ["list", "int", "dict", "set", "str", "float"]
    for i in range(6):
        if factory is builtin[i]:
            return "<class '" + names[i] + "'>"
    if hasattr(factory, "__name__"):
        return "<function " + factory.__name__ + ">"
    return repr(factory)


class defaultdict(_Mapping):
    def __init__(self, default_factory=None, other=None, **kwds):
        if default_factory is not None and not callable(default_factory):
            raise TypeError("first argument must be callable or None")
        self.default_factory = default_factory
        self._d = {}
        if other is not None:
            self.update(other)
        if kwds:
            self.update(kwds)

    def __getitem__(self, key):
        d = self._d
        if key in d:
            return d[key]
        factory = self.default_factory
        if factory is None:
            raise KeyError(key)
        value = factory()
        d[key] = value
        return value

    def update(self, other=None, **kwds):
        if other is not None:
            if _is_mapping(other):
                for key, value in other.items():
                    self._d[key] = value
            else:
                for key, value in other:
                    self._d[key] = value
        if kwds:
            self.update(kwds)

    def copy(self):
        return type(self)(self.default_factory, self._d)

    def __repr__(self):
        return (type(self).__name__ + "(" + _factory_repr(self.default_factory) + ", "
                + repr(self._d) + ")")


# ---------------------------------------------------------------- OrderedDict

class OrderedDict(_Mapping):
    def __init__(self, other=None, **kwds):
        self._d = {}
        if other is not None:
            self.update(other)
        if kwds:
            self.update(kwds)

    def __delitem__(self, key):
        del self._d[key]

    def update(self, other=None, **kwds):
        if other is not None:
            if _is_mapping(other):
                for key, value in other.items():
                    self._d[key] = value
            else:
                for key, value in other:
                    self._d[key] = value
        if kwds:
            self.update(kwds)

    def move_to_end(self, key, last=True):
        d = self._d
        if key not in d:
            raise KeyError(key)
        value = d[key]
        del d[key]
        if last:
            d[key] = value
            return None
        # to the front: there is no way but to build the dict again
        front = {key: value}
        for k, v in d.items():
            front[k] = v
        self._d = front

    def popitem(self, last=True):
        d = self._d
        if not d:
            raise KeyError("dictionary is empty")
        if last:
            key = list(d)[-1]
        else:
            key = next(iter(d))
        value = d[key]
        del d[key]
        return (key, value)

    def copy(self):
        return type(self)(self)

    def __eq__(self, other):
        if isinstance(other, OrderedDict):
            return list(self._d.items()) == list(other._d.items())
        return _Mapping.__eq__(self, other)

    def __repr__(self):
        name = type(self).__name__
        if not self._d:
            return name + "()"
        return name + "(" + repr(self._d) + ")"


# ---------------------------------------------------------------- namedtuple

_KEYWORDS = ["False", "None", "True", "and", "as", "assert", "async", "await", "break", "class",
             "continue", "def", "del", "elif", "else", "except", "finally", "for", "from",
             "global", "if", "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass",
             "raise", "return", "try", "while", "with", "yield"]


def _is_name(text):
    if not text or text[0].isdigit():
        return False
    for c in text:
        if not (c == "_" or c.isalnum() or ord(c) >= 128):
            return False
    return True


def _field_list(field_names):
    if isinstance(field_names, str):
        field_names = field_names.replace(",", " ").split()
    return [str(name) for name in field_names]


def _missing_message(typename, names):
    quoted = [repr(n) for n in names]
    if len(quoted) == 1:
        text = quoted[0]
    elif len(quoted) == 2:
        text = quoted[0] + " and " + quoted[1]
    else:
        text = ", ".join(quoted[:-1]) + ", and " + quoted[-1]
    plural = "" if len(names) == 1 else "s"
    return (typename + ".__new__() missing " + str(len(names)) + " required positional argument"
            + plural + ": " + text)


def namedtuple(typename, field_names, rename=False, defaults=None, module=None):
    names = _field_list(field_names)
    typename = str(typename)
    if rename:
        seen = []
        for i in range(len(names)):
            name = names[i]
            if not _is_name(name) or name in _KEYWORDS or name.startswith("_") or name in seen:
                names[i] = "_" + str(i)
            seen.append(name)
    for name in [typename] + names:
        if not _is_name(name):
            raise ValueError("Type names and field names must be valid identifiers: " + repr(name))
        if name in _KEYWORDS:
            raise ValueError("Type names and field names cannot be a keyword: " + repr(name))
    seen = []
    for name in names:
        if name.startswith("_") and not rename:
            raise ValueError("Field names cannot start with an underscore: " + repr(name))
        if name in seen:
            raise ValueError("Encountered duplicate field name: " + repr(name))
        seen.append(name)
    values = [] if defaults is None else list(defaults)
    if len(values) > len(names):
        raise TypeError("Got more default values than field names")
    count = len(names)
    first_default = count - len(values)
    default_of = {}
    for i in range(len(values)):
        default_of[names[first_default + i]] = values[i]

    class NamedTuple:
        def __init__(_me, *args, **kwds):
            given = len(args)
            if given > count:
                takes = str(count + 1)
                if default_of:
                    takes = "from " + str(count + 1 - len(default_of)) + " to " + takes
                raise TypeError(typename + ".__new__() takes " + takes
                                + " positional arguments but " + str(given + 1) + " were given")
            for i in range(given):
                setattr(_me, names[i], args[i])
            for key in kwds:
                if key not in names:
                    raise TypeError(typename + ".__new__() got an unexpected keyword argument "
                                    + repr(key))
                if names.index(key) < given:
                    raise TypeError(typename + ".__new__() got multiple values for argument "
                                    + repr(key))
                setattr(_me, key, kwds[key])
            absent = []
            for i in range(given, count):
                name = names[i]
                if name not in kwds:
                    if name in default_of:
                        setattr(_me, name, default_of[name])
                    else:
                        absent.append(name)
            if absent:
                raise TypeError(_missing_message(typename, absent))

        def _values(_me):
            return tuple([getattr(_me, name) for name in names])

        @classmethod
        def _make(cls, iterable):
            items = list(iterable)
            if len(items) != count:
                raise TypeError("Expected " + str(count) + " arguments, got " + str(len(items)))
            return cls(*items)

        def _replace(_me, **kwds):
            fields = _me._asdict()
            wrong = [k for k in kwds if k not in fields]
            if wrong:
                raise ValueError("Got unexpected field names: " + repr(wrong))
            fields.update(kwds)
            return type(_me)(**fields)

        def _asdict(_me):
            out = {}
            for name in names:
                out[name] = getattr(_me, name)
            return out

        def __len__(_me):
            return count

        def __getitem__(_me, i):
            if isinstance(i, int) and (i >= count or i < -count):
                raise IndexError("tuple index out of range")
            return _me._values()[i]

        def __iter__(_me):
            return iter(_me._values())

        def __eq__(_me, other):
            if isinstance(other, tuple):
                return _me._values() == other
            return hasattr(other, "_fields") and _me._values() == list(other)

        def __lt__(_me, other):
            return _me._values() < list(other)

        def __le__(_me, other):
            return _me._values() <= list(other)

        def __gt__(_me, other):
            return _me._values() > list(other)

        def __ge__(_me, other):
            return _me._values() >= list(other)

        def __hash__(_me):
            return hash(_me._values())

        def __add__(_me, other):
            return _me._values() + list(other)

        def __repr__(_me):
            parts = [name + "=" + repr(getattr(_me, name)) for name in names]
            return typename + "(" + ", ".join(parts) + ")"

        _fields = tuple(names)
        _field_defaults = default_of

    return NamedTuple


# ---------------------------------------------------------------- ChainMap

class ChainMap:
    def __init__(self, *maps):
        self.maps = list(maps) if maps else [{}]

    def __getitem__(self, key):
        for m in self.maps:
            if key in m:
                return m[key]
        raise KeyError(key)

    def __setitem__(self, key, value):
        self.maps[0][key] = value

    def __contains__(self, key):
        for m in self.maps:
            if key in m:
                return True
        return False

    def _merged(self):
        order = {}
        for i in range(len(self.maps) - 1, -1, -1):
            for key in self.maps[i]:
                order[key] = None
        for key in order:
            order[key] = self[key]
        return order

    def __len__(self):
        return len(self._merged())

    def __iter__(self):
        return iter(self._merged())

    def get(self, key, default=None):
        for m in self.maps:
            if key in m:
                return m[key]
        return default

    def keys(self):
        return self._merged().keys()

    def values(self):
        return self._merged().values()

    def items(self):
        return self._merged().items()

    def pop(self, key, default=_missing):
        first = self.maps[0]
        if key in first:
            value = first[key]
            del first[key]
            return value
        if default is _missing:
            raise KeyError("Key not found in the first mapping: " + repr(key))
        return default

    def clear(self):
        self.maps[0].clear()

    def copy(self):
        return type(self)(self.maps[0].copy(), *self.maps[1:])

    def new_child(self, m=None, **kwds):
        if m is None:
            m = kwds
        elif kwds:
            m.update(kwds)
        return type(self)(m, *self.maps)

    def __eq__(self, other):
        if isinstance(other, ChainMap):
            other = other._merged()
        return self._merged() == _plain(other)

    def __repr__(self):
        return type(self).__name__ + "(" + ", ".join([repr(m) for m in self.maps]) + ")"


# ---------------------------------------------------------------- UserDict

class UserDict(_Mapping):
    def __init__(self, other=None, **kwds):
        self._d = {}
        self.update(other, **kwds)

    @property
    def data(self):
        return self._d

    @data.setter
    def data(self, value):
        self._d = value

    def __getitem__(self, key):
        if key in self._d:
            return self._d[key]
        return self.__missing__(key)

    def __missing__(self, key):
        raise KeyError(key)

    def __delitem__(self, key):
        del self._d[key]

    # through self[key] = value, which a subclass writes over
    def update(self, other=None, **kwds):
        if other is not None:
            for key, value in other.items() if _is_mapping(other) else other:
                self[key] = value
        for key, value in kwds.items():
            self[key] = value

    def __repr__(self):
        return repr(self._d)

    def copy(self):
        return self.__copy__()

    def __copy__(self):
        made = object.__new__(type(self))
        made.__dict__.update(self.__dict__)
        made._d = dict(self._d)
        return made
