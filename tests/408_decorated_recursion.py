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


# A default that is not a constant has a register of its own, which the def shares while it runs
def plus(k):
    def wrap(f):
        def inner(*a):
            return f(*a) + k
        return inner
    return wrap


def defaults(a, b):
    @plus(100)
    @plus(1000)
    def go(n, m=a, *, z=b * 2):
        if n <= 0:
            return b + z
        return go(n - 1) + m % 5
    return go(2), go(1, 9)


print(defaults(1, 2))


def tagged(k):
    def wrap(c):
        c.tag = k
        return c
    return wrap


def classes(a, b):
    @tagged(a)
    @tagged(b)
    class Box:
        @plus(b)
        def get(self, n, m=a, seen=[a, b]):
            return n + m + len(seen) if n <= 0 else self.get(n - 1) + a

        @staticmethod
        @plus(a)
        def free(n=b):
            return n * 2

        @tagged(a + b)
        class In:
            def f(self, x=a):
                return x

    box = Box()
    return box.get(3), box.get(0, 7), Box.free(), Box.tag, Box.In.tag, Box.In().f()


print(classes(3, 4))
