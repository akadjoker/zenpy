# Functions hold attributes: a counter, functools.wraps, cache_info(). __doc__ is the docstring.
import functools
from functools import wraps, lru_cache, cache, cached_property, singledispatch, total_ordering, partial


def count(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        wrapper.calls += 1
        return f(*args, **kwargs)
    wrapper.calls = 0
    return wrapper


@count
def add(a, b=1):
    """Adds."""
    return a + b


assert add(1) == 2 and add(1, b=5) == 6 and add.calls == 2
assert (add.__name__, add.__doc__, add.__wrapped__(3, 4)) == ("add", "Adds.", 7)


def plain(x):
    'One line.'
    return x


def none():
    return "not a docstring"


assert plain.__doc__ == "One line." and none.__doc__ is None and plain.__name__ == "plain"
plain.tag = "t"
plain.items = []
plain.items.append(1)
plain.tag += "!"
assert plain.tag == "t!" and plain.items == [1] and plain.__dict__ == {"tag": "t!", "items": [1]}
assert hasattr(plain, "tag") and not hasattr(plain, "other") and getattr(plain, "other", 5) == 5
setattr(plain, "other", lambda v, w=2: v * w)
assert plain.other(4) == 8 and plain.other(4, w=3) == 12
plain.__name__ = "renamed"
assert plain.__name__ == "renamed"
for name in ("nothing", "gone"):
    try:
        getattr(plain, name)
        assert False
    except AttributeError as e:
        assert str(e) == f"'function' object has no attribute '{name}'"
try:
    plain.missing()
    assert False
except AttributeError as e:
    assert str(e) == "'function' object has no attribute 'missing'"


class Greeter:
    def hello(self):
        """Says hello."""
        return "hello"

    @functools.wraps(plain)
    def other(self):
        return 1


assert Greeter.hello.__doc__ == Greeter().hello.__doc__ == "Says hello." and Greeter().hello.__name__ == "hello"


def timed(label):
    def decorate(f):
        @functools.wraps(f)
        def inner(*args):
            return label + str(f(*args))
        return inner
    return decorate


makers = [timed("n")(lambda v: v) for _ in range(300)]
assert [m(k) for k, m in enumerate(makers)][299] == "n299" and makers[0].__wrapped__(2) == 2


@lru_cache(maxsize=2)
def square(n):
    return n * n


assert [square(n) for n in (1, 2, 1, 3, 2)] == [1, 4, 1, 9, 4]
assert square.cache_info() == (1, 4, 2, 2) and square.cache_info().hits == 1
print(square.cache_info())
square.cache_clear()
assert square.cache_info().currsize == 0 and square.__name__ == "square"


@cache
def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)


assert fib(60) == 1548008755920 and fib.cache_info().misses == 61


class Circle:
    made = 0

    def __init__(self, r):
        self.r = r

    @cached_property
    def area(self):
        Circle.made += 1
        return self.r * self.r * 3


c = Circle(2)
assert (c.area, c.area, Circle.made) == (12, 12, 1)


@singledispatch
def show(x):
    return "object"


@show.register(int)
def show_int(x):
    return "int"


@show.register(list)
@show.register(Circle)
def show_many(x):
    return "many"


assert [show(v) for v in (1, True, [1], Circle(1), "s", 2.5)] == ["int", "int", "many", "many", "object", "object"]


@total_ordering
class Version:
    def __init__(self, major, minor):
        self.key = (major, minor)

    def __eq__(self, other):
        return self.key == other.key

    def __lt__(self, other):
        if not isinstance(other, Version):
            return NotImplemented
        return self.key < other.key


a, b = Version(1, 2), Version(1, 10)
assert a < b and a <= b and b > a and b >= a and not a >= b and a <= Version(1, 2) and max(a, b) is b
try:
    a <= 3
    assert False
except TypeError as e:
    print(e)


@functools.total_ordering
class Size:
    def __init__(self, n):
        self.n = n

    def __eq__(self, other):
        return self.n == other.n

    def __ge__(self, other):
        return self.n >= other.n


assert Size(1) < Size(2) and Size(2) > Size(1) and Size(1) <= Size(1) and not Size(1) > Size(1)
half = partial(show_int, 1)
named = partial(add, 1, b=2)
assert half() == "int" and half.func is show_int and half.args == (1,) and half.keywords == {}
assert named() == 3 and named.args == (1,) and named.keywords == {"b": 2}
print("ok")
