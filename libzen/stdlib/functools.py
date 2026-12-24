# functools: reduce, partial, cmp_to_key, lru_cache, cache. See docs/zenpy_functools.md.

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

    if keywords:
        return with_keywords
    return positional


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
    if maxsize == 0:
        def uncached(*args, **kw):
            _check_hashable(args)
            return func(*args, **kw)
        return uncached

    store = {}

    def cached(*args, **kw):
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
            return value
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
    return cached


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
