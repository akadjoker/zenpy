# The wrong number of arguments, in CPython's words, through every way to call. Expected values from CPython.

said = []


def say(*parts):
    said.append(" ".join([str(p) for p in parts]))

class A:
    def __init__(self, x=1):
        self.x = x

    def m(self, a, b, c):
        pass

    def z(self):
        pass

    def d(self, a, b=2, *rest):
        pass

    @staticmethod
    def s(a):
        pass

    @classmethod
    def c(cls, a):
        pass

    def gen(self, a):
        yield a


class B(A):
    def __init__(self):
        super().__init__(1, 2)

    def z(self):
        super().z(5)

    def m(self):
        super().m(1)


def f(a, b=2):
    pass


def n():
    pass


def one(a):
    pass


def v(a, b, *r):
    pass


def g(a, b):
    yield a


def t(fn, *args):
    try:
        fn(*args)
        say("no error")
    except TypeError as e:
        say(e)


a = A()
t(a.m, 1)
t(a.m)
t(a.m, 1, 2)
t(a.z, 1)
t(a.d)
t(a.s)
t(a.s, 1, 2)
t(A.s)
t(a.c)
t(A.c, 1, 2)
t(a.gen)
t(f)
t(f, 1, 2, 3)
t(n, 1)
t(one)
t(one, 1, 2)
t(v)
t(v, 1)
t(g, 1)
t(A, 1, 2)
t(B)
t(lambda: a.m(1))
t(lambda: a.m(*[1, 2]))
t(lambda: a.z(1))
t(lambda: a.d())
t(lambda: a.s(1, 2))
t(lambda: a.s())
t(lambda: a.c(1, 2))
t(lambda: a.gen(1, 2))
t(lambda: A.m(a, 1))
t(lambda: A(1, 2, 3))
t(lambda: f())
t(lambda: f(1, 2, 3))
t(lambda: n(1))
t(lambda: v())
t(lambda: g(1, 2, 3))
t(lambda x: x)
t(lambda: list(map(f, [1], [2], [3])))
t(lambda: v(**{"a": 1}))
t(lambda: a.m(**{"c": 1}))
t(lambda: a.m(1, **{"zz": 1}))

expected = [
    "A.m() missing 2 required positional arguments: 'b' and 'c'",
    "A.m() missing 3 required positional arguments: 'a', 'b', and 'c'",
    "A.m() missing 1 required positional argument: 'c'",
    "A.z() takes 1 positional argument but 2 were given",
    "A.d() missing 1 required positional argument: 'a'",
    "A.s() missing 1 required positional argument: 'a'",
    "A.s() takes 1 positional argument but 2 were given",
    "A.s() missing 1 required positional argument: 'a'",
    "A.c() missing 1 required positional argument: 'a'",
    "A.c() takes 2 positional arguments but 3 were given",
    "A.gen() missing 1 required positional argument: 'a'",
    "f() missing 1 required positional argument: 'a'",
    "f() takes from 1 to 2 positional arguments but 3 were given",
    "n() takes 0 positional arguments but 1 was given",
    "one() missing 1 required positional argument: 'a'",
    "one() takes 1 positional argument but 2 were given",
    "v() missing 2 required positional arguments: 'a' and 'b'",
    "v() missing 1 required positional argument: 'b'",
    "g() missing 1 required positional argument: 'b'",
    "A.__init__() takes from 1 to 2 positional arguments but 3 were given",
    "A.__init__() takes from 1 to 2 positional arguments but 3 were given",
    "A.m() missing 2 required positional arguments: 'b' and 'c'",
    "A.m() missing 1 required positional argument: 'c'",
    "A.z() takes 1 positional argument but 2 were given",
    "A.d() missing 1 required positional argument: 'a'",
    "A.s() takes 1 positional argument but 2 were given",
    "A.s() missing 1 required positional argument: 'a'",
    "A.c() takes 2 positional arguments but 3 were given",
    "A.gen() takes 2 positional arguments but 3 were given",
    "A.m() missing 2 required positional arguments: 'b' and 'c'",
    "A.__init__() takes from 1 to 2 positional arguments but 4 were given",
    "f() missing 1 required positional argument: 'a'",
    "f() takes from 1 to 2 positional arguments but 3 were given",
    "n() takes 0 positional arguments but 1 was given",
    "v() missing 2 required positional arguments: 'a' and 'b'",
    "g() takes 2 positional arguments but 3 were given",
    "<lambda>() missing 1 required positional argument: 'x'",
    "f() takes from 1 to 2 positional arguments but 3 were given",
    "v() missing 1 required positional argument: 'b'",
    "A.m() missing 2 required positional arguments: 'a' and 'b'",
    "A.m() got an unexpected keyword argument 'zz'",
]
for i, line in enumerate(expected):
    assert said[i] == line, f"{i}: {said[i]!r}, not {line!r}"
assert len(said) == len(expected)
print("ok")
