# functools: reduce, partial, wraps, cmp_to_key, lru_cache, cache, cached_property, singledispatch, total_ordering.
# See docs/zenpy_functools.md.
from collections import namedtuple

_missing = ["<missing>"]


class _KwMark:
    pass


_kwmark = _KwMark()


def reduce(function, iterable, initial=_missing):
    it = iter(iterable)
    value = initial
    if value is _missing:
        value = next(it, _missing)
        if value is _missing:
            raise TypeError("reduce() of empty iterable with no initial value")
    for x in it:
        value = function(value, x)
    return value


def partial(*args, **keywords):
    if len(args) == 0:
        raise TypeError("type 'partial' takes at least one argument")
    func = args[0]
    if not callable(func):
        raise TypeError("the first argument must be callable")
    pre = list(args[1:])

    def with_keywords(*more, **kw):
        if kw:
            merged = dict(keywords)
            merged.update(kw)
        else:
            merged = keywords
        return func(*(pre + more), **merged)

    def positional(*more, **kw):
        if kw:
            return func(*(pre + more), **kw)
        return func(*(pre + more))

    made = with_keywords if keywords else positional
    made.func = func
    made.args = tuple(pre)
    made.keywords = keywords
    return made


class _CmpKey:
    def __init__(self, mycmp, obj):
        self.mycmp = mycmp
        self.obj = obj

    def __lt__(self, other):
        return self.mycmp(self.obj, other.obj) < 0

    def __gt__(self, other):
        return self.mycmp(self.obj, other.obj) > 0

    def __le__(self, other):
        return self.mycmp(self.obj, other.obj) <= 0

    def __ge__(self, other):
        return self.mycmp(self.obj, other.obj) >= 0

    def __eq__(self, other):
        return self.mycmp(self.obj, other.obj) == 0


def cmp_to_key(mycmp):
    def key(obj):
        return _CmpKey(mycmp, obj)
    return key


WRAPPER_ASSIGNMENTS = ("__name__", "__qualname__", "__doc__")
WRAPPER_UPDATES = ("__dict__",)


def update_wrapper(wrapper, wrapped, assigned=WRAPPER_ASSIGNMENTS, updated=WRAPPER_UPDATES):
    for name in assigned:
        if hasattr(wrapped, name):
            setattr(wrapper, name, getattr(wrapped, name))
    for name in updated:
        getattr(wrapper, name).update(getattr(wrapped, name, {}))
    wrapper.__wrapped__ = wrapped
    return wrapper


def wraps(wrapped, assigned=WRAPPER_ASSIGNMENTS, updated=WRAPPER_UPDATES):
    def decorate(wrapper):
        return update_wrapper(wrapper, wrapped, assigned, updated)
    return decorate


_CacheInfo = namedtuple("CacheInfo", ["hits", "misses", "maxsize", "currsize"])


def _check_hashable(values):
    # zen would hash a dict or a set by identity and cache a stale result
    for v in values:
        if isMap(v):
            raise TypeError("unhashable type: 'dict'")
        if isinstance(v, set):
            raise TypeError("unhashable type: 'set'")


def _make_key(args, kw, typed):
    key = list(args)
    if kw:
        key.append(_kwmark)
        for name, value in kw.items():
            key.append(name)
            key.append(value)
    if typed:
        for v in args:
            key.append(type(v))
        for v in kw.values():
            key.append(type(v))
    return key


def _cached(func, maxsize, typed):
    hits = misses = 0
    store = {}

    def cache_info():
        return _CacheInfo(hits, misses, maxsize, len(store))

    def cache_clear():
        nonlocal hits, misses
        hits = misses = 0
        store.clear()

    def finish(wrapper):
        update_wrapper(wrapper, func)
        wrapper.cache_info = cache_info
        wrapper.cache_clear = cache_clear
        wrapper.cache_parameters = lambda: {"maxsize": maxsize, "typed": typed}
        return wrapper

    if maxsize == 0:
        def uncached(*args, **kw):
            nonlocal misses
            _check_hashable(args)
            misses += 1
            return func(*args, **kw)
        return finish(uncached)

    def cached(*args, **kw):
        nonlocal hits, misses
        if kw or typed:
            key = _make_key(args, kw, typed)
        elif len(args) == 1:
            # as CPython: a lone int or str is its own key, so f(1) and f(1.0) differ
            key = args[0]
            if not (isInt(key) or isString(key)):
                key = args
        else:
            key = args
        value = store.get(key, _missing)
        if value is not _missing:
            if maxsize is not None:
                del store[key]
                store[key] = value      # now the most recently used
            hits += 1
            return value
        misses += 1
        if kw:
            _check_hashable(args)
            _check_hashable(list(kw.values()))
            value = func(*args, **kw)
        else:
            if key is args or typed:        # a lone int or str needs no check
                _check_hashable(args)
            value = func(*args)
        if maxsize is not None and len(store) >= maxsize and key not in store:
            del store[next(iter(store))]
        store[key] = value
        return value
    return finish(cached)


def lru_cache(maxsize=128, typed=False):
    if isInt(maxsize):
        if maxsize < 0:
            maxsize = 0
    elif callable(maxsize) and isBool(typed):
        return _cached(maxsize, 128, typed)
    elif maxsize is not None:
        raise TypeError("Expected first argument to be an integer, a callable, or None")

    def decorate(func):
        return _cached(func, maxsize, typed)
    return decorate


def cache(user_function):
    return _cached(user_function, None, False)


def cached_property(func):
    slot = "_cached_" + func.__name__

    def read(self):
        if not hasattr(self, slot):
            setattr(self, slot, func(self))
        return getattr(self, slot)
    return property(read)


def singledispatch(func):
    table = {}

    def dispatch(cls):
        kinds = getattr(cls, "__mro__", None) or [cls]
        for kind in kinds:
            if kind in table:
                return table[kind]
        if cls == "bool" and "int" in table:
            return table["int"]
        return func

    def register(cls, implementation=None):
        if isinstance(cls, (list, tuple)):      # int | float
            if implementation is None:
                return lambda f: register(cls, f)
            for one in cls:
                register(one, implementation)
            return implementation
        if not isinstance(cls, type):
            raise TypeError(f"Invalid first argument to `register()`: {cls!r}. Use either `@register(some_class)` or "
                            "plain `@register` on an annotated function.")
        if implementation is None:
            return lambda f: register(cls, f)
        # type(1) is the name "int", and so is the key of the function int
        table[cls if hasattr(cls, "__mro__") else cls.__name__] = implementation
        return implementation

    def wrapper(*args, **kw):
        if not args:
            raise TypeError(f"{func.__name__} requires at least 1 positional argument")
        return dispatch(type(args[0]))(*args, **kw)

    update_wrapper(wrapper, func)
    register.__by_annotation__ = True   # the compiler gives it the type of `@area.register` over `def _(shape: Circle)`
    wrapper.register = register
    wrapper.dispatch = lambda cls: dispatch(cls if hasattr(cls, "__mro__") else cls.__name__)
    return wrapper


def total_ordering(cls):
    raise TypeError("the compiler writes these methods: put @total_ordering or @functools.total_ordering above the class")
