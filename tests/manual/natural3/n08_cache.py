"""Caches: functools, a hand-made LRU, a decorator with arguments and one with a time limit."""
import functools
import threading
from collections import OrderedDict
from contextlib import contextmanager
from functools import lru_cache, partial, wraps

MISSING = object()


class LRUCache:
    """Keeps the `maxsize` most recently used items.

    >>> c = LRUCache(2)
    >>> c["a"] = 1
    """

    def __init__(self, maxsize=128, on_evict=None):
        if maxsize <= 0:
            raise ValueError("maxsize must be positive")
        self.maxsize = maxsize
        self.on_evict = on_evict
        self._data = OrderedDict()
        self._lock = threading.RLock()
        self.hits = self.misses = 0

    def __getitem__(self, key):
        with self._lock:
            value = self._data[key]
            self._data.move_to_end(key)
            return value

    def __setitem__(self, key, value):
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                old = self._data.popitem(last=False)
                if self.on_evict:
                    self.on_evict(*old)

    def __delitem__(self, key):
        del self._data[key]

    def __contains__(self, key):
        return key in self._data

    def __len__(self):
        return len(self._data)

    def __iter__(self):
        yield from reversed(self._data)

    def get(self, key, default=None):
        try:
            value = self[key]
        except KeyError:
            self.misses += 1
            return default
        self.hits += 1
        return value

    def __repr__(self):
        items = ", ".join(f"{k!r}: {v!r}" for k, v in self._data.items())
        return f"<{self.__class__.__name__} {len(self)}/{self.maxsize} {{{items}}}>"


def cached(maxsize=32, *, key=None, typed=False):
    def decorator(function):
        cache = LRUCache(maxsize)

        @wraps(function)
        def wrapper(*args, **kwargs):
            k = key(*args, **kwargs) if key else (args, tuple(sorted(kwargs.items())))
            if typed:
                k = (k, tuple(type(a) for a in args))
            value = cache.get(k, MISSING)
            if value is MISSING:
                value = cache[k] = function(*args, **kwargs)
            return value

        wrapper.cache = cache
        wrapper.uncached = function
        return wrapper
    return decorator


class expiring:
    """A decorator written as a class: forgets a value after `ttl` ticks of the clock."""

    def __init__(self, ttl, clock):
        self.ttl, self.clock = ttl, clock
        self.values = {}

    def __call__(self, function):
        def inner(arg):
            when, value = self.values.get(arg, (None, None))
            if when is None or self.clock() - when >= self.ttl:
                value = function(arg)
                self.values[arg] = self.clock(), value
            return value
        return functools.update_wrapper(inner, function)


calls = []


def traced(function=None, *, label=None):
    if function is None:
        return partial(traced, label=label)

    @wraps(function)
    def inner(*args, **kwargs):
        shown = [repr(a) for a in args] + [f"{k}={v!r}" for k, v in kwargs.items()]
        calls.append(f"{label or function.__name__}({', '.join(shown)})")
        return function(*args, **kwargs)
    return inner


@lru_cache(maxsize=None)
def fib(n):
    """The n-th Fibonacci number."""
    return n if n < 2 else fib(n - 1) + fib(n - 2)


@cached(maxsize=3)
@traced(label="slow")
def area(width, height=1, *, unit="m"):
    """Area of a rectangle."""
    return f"{width * height}{unit}2"


@traced
def shout(text):
    return text.upper()


class Circle:
    def __init__(self, r):
        self.r = r

    @functools.cached_property
    def area(self):
        calls.append("computing")
        return round(3.14159 * self.r ** 2, 3)


@contextmanager
def counting(name):
    before = len(calls)
    try:
        yield calls
    finally:
        print(f"{name}: {len(calls) - before} calls")


def main():
    print(fib(80), fib.cache_info(), fib.__name__, fib.__doc__)
    fib.cache_clear()
    print(fib.cache_info().currsize)

    evicted = []
    c = LRUCache(3, on_evict=lambda k, v: evicted.append((k, v)))
    for i, letter in enumerate("abcab"):
        c[letter] = i
    c["d"] = 9
    print(c, list(c), evicted, c.get("zz", "none"), c.get("a"), c.hits, c.misses, "c" in c)
    del c["d"]
    try:
        del c["d"]
    except KeyError as err:
        print("KeyError", err, len(c), bool(c))
    try:
        LRUCache(0)
    except ValueError as err:
        print(err)

    with counting("areas"):
        print(area(2, 3), area(2, 3), area(2, height=3), area(2, height=3, unit="cm"), area(5), area(2, 3))
    print(area.__name__, "|", area.__doc__, "|", len(area.cache), area.uncached(1))
    print(shout("hi"), shout.__name__, shout.__wrapped__("x"), calls[-1])

    ticks = iter(range(0, 100, 4))
    now = [0]

    def clock():
        return now[0]

    @expiring(10, clock)
    def load(name):
        return f"{name}@{next(ticks)}"

    got = []
    for t in (0, 5, 9, 10, 15, 25):
        now[0] = t
        got.append(load("conf"))
    print(got, load.__name__)

    shape = Circle(2)
    with counting("circle"):
        print(shape.area, shape.area, "area" in shape.__dict__)
    dispatch_demo()


@functools.singledispatch
def describe(value):
    return f"something: {value}"


@describe.register
def _(value: int):
    return f"the number {value}"


@describe.register(list)
@describe.register(tuple)
def _(value):
    return f"{len(value)} things: " + "; ".join(describe(v) for v in value)


@functools.total_ordering
class Version:
    def __init__(self, text):
        self.parts = tuple(map(int, text.split(".")))

    def __eq__(self, other):
        return self.parts == other.parts

    def __lt__(self, other):
        return self.parts < other.parts

    def __str__(self):
        return ".".join(map(str, self.parts))


def dispatch_demo():
    print(describe([1, "two", (3, 4.5)]))
    versions = [Version(v) for v in "1.10 1.9 1.9.1 0.99".split()]
    print(*sorted(versions), "|", max(versions), versions[0] >= versions[1])
    print(functools.reduce(lambda a, b: a * b, range(1, 7)), sorted(["b", "C", "a"], key=functools.cmp_to_key(lambda a, b: (a.lower() > b.lower()) - (a.lower() < b.lower()))))


if __name__ == "__main__":
    main()
