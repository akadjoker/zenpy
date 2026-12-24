# dataclasses: the methods of a @dataclass are written into its source when the file is compiled
# (dataclass_source.cpp); here is what a program calls when it runs.
from copy import deepcopy


class FrozenInstanceError(AttributeError):
    pass


def _frozen_error(name):
    raise FrozenInstanceError("cannot assign to field '" + name + "'")


class _Missing:
    def __repr__(self):
        return "<dataclasses._MISSING_TYPE object>"


MISSING = _Missing()


class InitVar:
    pass


class KW_ONLY:
    pass


class Field:
    def __init__(self, name, init, repr, compare, default):
        self.name = name
        self.init = init
        self.repr = repr
        self.compare = compare
        self.default = default


def dataclass(cls=None, **options):
    if cls is None:
        return dataclass
    if not hasattr(cls, "_dc_fields"):
        raise TypeError("zenpy writes the methods of a dataclass when it compiles the file: write the decorator as "
                        "@dataclass or @dataclasses.dataclass over the class statement")
    names = [row[0] for row in cls._dc_fields()]
    for base in cls.__bases__:
        if hasattr(base, "_dc_fields"):
            for row in base._dc_fields():
                if row[0] not in names:
                    raise TypeError("dataclass " + cls.__name__ + ": its base " + base.__name__ + " is a dataclass of "
                                    "another file; in zenpy both must be in the same one")
    return cls


def field(**options):
    raise TypeError("field() is only for the fields of a class under @dataclass")


def is_dataclass(thing):
    return hasattr(thing, "_dc_fields")


def fields(thing):
    if not hasattr(thing, "_dc_fields"):
        raise TypeError("must be called with a dataclass type or instance")
    cls = thing if isinstance(thing, type) else type(thing)
    return [Field(name, init, repr, compare, getattr(cls, name, MISSING) if kind == "value" else MISSING)
            for name, init, repr, compare, kind in thing._dc_fields()]


def _plain(value, make):
    if hasattr(value, "_dc_fields"):
        return make([(row[0], _plain(getattr(value, row[0]), make)) for row in value._dc_fields()])
    if isinstance(value, tuple):
        return tuple([_plain(v, make) for v in value])
    if isinstance(value, list):
        return [_plain(v, make) for v in value]
    if isinstance(value, dict):
        return {_plain(k, make): _plain(v, make) for k, v in value.items()}
    return deepcopy(value)


def _instance(thing, who):
    if isinstance(thing, type) or not hasattr(thing, "_dc_fields"):
        raise TypeError(who + "() should be called on dataclass instances")


def asdict(obj, dict_factory=dict):
    _instance(obj, "asdict")
    return _plain(obj, dict_factory)


def _values(pairs):
    return tuple([value for name, value in pairs])


def astuple(obj):
    _instance(obj, "astuple")
    return _plain(obj, _values)


def replace(obj, **changes):
    _instance(obj, "replace")
    for name, init, repr, compare, kind in obj._dc_fields():
        if not init:
            if name in changes:
                raise ValueError("field " + name + " is declared with init=False, it cannot be specified with replace()")
        elif name not in changes:
            changes[name] = getattr(obj, name)
    return type(obj)(**changes)
