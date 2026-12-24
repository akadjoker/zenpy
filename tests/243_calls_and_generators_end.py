# J62 A2, A11 and the super() extra: calls through decorators and natives, StopIteration inside a generator.
from collections import deque


def twice(fn):
    def run(*args, **kw):
        return fn(*args, **kw) * 2
    return run


@twice
def f(a, b=1):
    return a + b


assert f(a=1) == 4 and f(1, b=2) == 6


def three(a, b=2, *r):
    return [a, b, len(r)]


assert list(map(three, [1, 2])) == [[1, 2, 0], [2, 2, 0]]


def growing(x):
    junk = [[i] for i in range(200)]
    return [x, len(junk)]


assert list(map(growing, range(50))) == [[i, 200] for i in range(50)]


class Many:
    def __init__(self, *a):
        self.n = len(a)


assert Many(*range(40)).n == 40


class Last(deque):
    def __init__(self, items):
        super().__init__(items, maxlen=3)


assert list(Last([1, 2, 3, 4])) == [2, 3, 4]


def broken():
    yield 1
    raise StopIteration


g = broken()
assert next(g) == 1
try:
    next(g)
    assert False
except RuntimeError as e:
    assert str(e) == "generator raised StopIteration"
print("ok")
