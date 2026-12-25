# What `class Scope(dict)`, `class Stack(list)` and `class Pair(tuple)` derive from: classes over a value of the builtin
# type, which they make in __new__, so that it is there before (or without) super().__init__(). The compiler imports
# this module for them; see docs/zenpy_python_compat.md. VM::seal_class knows them by __as_dict__ and the rest.

_missing = ["<missing>"]


def _plain(x):
    return x._held_ if isinstance(x, (DictBase, ListBase, TupleBase)) else x


def _fill(d, other, kwds):
    if other is not _missing:
        if hasattr(other, "keys"):
            for key in other.keys():
                d[key] = other[key]
        else:
            d.update(dict(other))
    if kwds:
        d.update(kwds)


def _shallow_copy(x, held):
    cls = type(x)
    made = cls.__new__(cls)
    made.__dict__.update(x.__dict__)
    made._held_ = held
    return made


class DictBase:
    def __new__(cls, *args, **kwds):
        self = object.__new__(cls)
        self._held_ = {}
        return self

    def __init__(self, other=_missing, **kwds):
        if other is not _missing or kwds:
            _fill(self._held_, other, kwds)

    def __as_dict__(self):
        return self._held_

    def __getitem__(self, key):
        d = self._held_
        if key in d:
            return d[key]
        return self.__missing__(key)

    def __missing__(self, key):
        raise KeyError(key)

    def __setitem__(self, key, value):
        self._held_[key] = value

    def __delitem__(self, key):
        del self._held_[key]

    def __contains__(self, key):
        return key in self._held_

    def __len__(self):
        return len(self._held_)

    def __iter__(self):
        return iter(self._held_)

    def __reversed__(self):
        return reversed(list(self._held_))

    def __repr__(self):
        return repr(self._held_)

    def __eq__(self, other):
        return self._held_ == _plain(other)

    def __or__(self, other):
        return self._held_ | _plain(other)

    def __ror__(self, other):
        return other | self._held_

    def __ior__(self, other):
        _fill(self._held_, other, None)
        return self

    def __copy__(self):
        return _shallow_copy(self, dict(self._held_))

    def get(self, key, default=None):
        return self._held_.get(key, default)

    def keys(self):
        return self._held_.keys()

    def values(self):
        return self._held_.values()

    def items(self):
        return self._held_.items()

    def update(self, other=_missing, **kwds):
        _fill(self._held_, other, kwds)

    def setdefault(self, key, default=None):
        return self._held_.setdefault(key, default)

    def pop(self, key, default=_missing):
        if default is _missing:
            return self._held_.pop(key)
        return self._held_.pop(key, default)

    def popitem(self):
        return self._held_.popitem()

    def clear(self):
        self._held_.clear()

    def copy(self):
        return dict(self._held_)

    @classmethod
    def fromkeys(cls, keys, value=None):
        made = cls()
        for key in keys:
            made[key] = value
        return made


class ListBase:
    def __new__(cls, *args, **kwds):
        self = object.__new__(cls)
        self._held_ = []
        return self

    def __init__(self, items=()):
        self._held_[:] = items

    def __as_list__(self):
        return self._held_

    def __getitem__(self, at):
        return self._held_[at]

    def __setitem__(self, at, value):
        self._held_[at] = value

    def __delitem__(self, at):
        del self._held_[at]

    def __contains__(self, x):
        return x in self._held_

    def __len__(self):
        return len(self._held_)

    def __iter__(self):
        return iter(self._held_)

    def __reversed__(self):
        return reversed(self._held_)

    def __repr__(self):
        return repr(self._held_)

    def __eq__(self, other):
        return self._held_ == _plain(other)

    def __lt__(self, other):
        return self._held_ < _plain(other)

    def __le__(self, other):
        return self._held_ <= _plain(other)

    def __gt__(self, other):
        return self._held_ > _plain(other)

    def __ge__(self, other):
        return self._held_ >= _plain(other)

    def __add__(self, other):
        return self._held_ + _plain(other)

    def __radd__(self, other):
        return other + self._held_

    def __iadd__(self, other):
        self._held_.extend(other)
        return self

    def __mul__(self, n):
        return self._held_ * n

    def __rmul__(self, n):
        return self._held_ * n

    def __imul__(self, n):
        self._held_[:] = self._held_ * n
        return self

    def __copy__(self):
        return _shallow_copy(self, list(self._held_))

    def append(self, x):
        self._held_.append(x)

    def extend(self, items):
        self._held_.extend(items)

    def insert(self, at, x):
        self._held_.insert(at, x)

    def pop(self, at=-1):
        return self._held_.pop(at)

    def remove(self, x):
        self._held_.remove(x)

    def clear(self):
        self._held_.clear()

    def index(self, x, *where):
        return self._held_.index(x, *where)

    def count(self, x):
        return self._held_.count(x)

    def reverse(self):
        self._held_.reverse()

    def sort(self, *, key=None, reverse=False):
        self._held_.sort(key=key, reverse=reverse)

    def copy(self):
        return list(self._held_)


class TupleBase:
    def __new__(cls, items=()):
        self = object.__new__(cls)
        self._held_ = tuple(items)
        return self

    def __init__(self, *args, **kwds):
        pass

    def __as_tuple__(self):
        return self._held_

    def __getitem__(self, at):
        return self._held_[at]

    def __contains__(self, x):
        return x in self._held_

    def __len__(self):
        return len(self._held_)

    def __iter__(self):
        return iter(self._held_)

    def __reversed__(self):
        return reversed(self._held_)

    def __repr__(self):
        return repr(self._held_)

    def __hash__(self):
        return hash(self._held_)

    def __eq__(self, other):
        return self._held_ == _plain(other)

    def __lt__(self, other):
        return self._held_ < _plain(other)

    def __le__(self, other):
        return self._held_ <= _plain(other)

    def __gt__(self, other):
        return self._held_ > _plain(other)

    def __ge__(self, other):
        return self._held_ >= _plain(other)

    def __add__(self, other):
        return self._held_ + _plain(other)

    def __radd__(self, other):
        return other + self._held_

    def __mul__(self, n):
        return self._held_ * n

    def __rmul__(self, n):
        return self._held_ * n

    def index(self, x, *where):
        return self._held_.index(x, *where)

    def count(self, x):
        return self._held_.count(x)


# iter(call, sentinel)
class CallIterator:
    def __init__(self, call, sentinel):
        if not callable(call):
            raise TypeError("iter(v, w): v must be callable")
        self.call = call
        self.sentinel = sentinel
        self.done = False

    def __iter__(self):
        return self

    def __next__(self):
        if not self.done:
            value = self.call()
            if value != self.sentinel:
                return value
            self.done = True
        raise StopIteration
