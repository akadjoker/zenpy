# A def inside a function that calls itself through its decorator: the name keeps its place under the call of the decorator.
from functools import lru_cache


def twice(f):
    junk = [1, 2, 3]
    def inner(*args):
        return f(*args)
    junk = False
    return inner


def named(text):
    a, b, c, d = 1, 2, 3, 4
    def wrap(f):
        spare = [a, b, c, d]
        def inner(*args):
            return f(*args) + (len(spare) if args[0] == 0 else 0)
        spare = [text]
        return inner
    return wrap


def outer(top, flag=False):
    @lru_cache
    def one(n):
        return 0 if n == 0 else max(one(n - 1), 1) + 1

    @lru_cache(maxsize=None)
    @twice
    @named("x")
    def two(n):
        if n == 0:
            return 0
        return two(n - 1) + 1

    if flag:
        @twice
        def two(n):
            return 100 if n == 0 else two(n - 1)
    return one(top), two(top)


print(outer(5), outer(4, True))


def by_name():
    g = twice(lambda n: 0 if n == 0 else g(n - 1) + 1)
    h = twice(twice(lambda n: "end" if n == 0 else h(n - 1)))
    return g(3), h(2)


print(by_name())


def pair():
    @twice
    def even(n):
        return True if n == 0 else odd(n - 1)

    @twice
    def odd(n):
        return False if n == 0 else even(n - 1)
    return even(6), odd(6)


print(pair())


def maker():
    @twice
    def deep(n):
        @twice
        def deeper(m):
            return n if m == 0 else deeper(m - 1)
        return deeper(n) if n < 3 else deep(n - 1) + 10
    return deep(4)


print(maker())
