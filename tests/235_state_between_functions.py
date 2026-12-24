# What the compiler remembers about the last code it made belongs to one function: a comparison that ends a lambda, a
# def, a method or a comprehension must not change the branch the next function starts with. Values from CPython.
lt = lambda v: v < 2


def after_lambda():
    n = 0
    while True:
        n += 1
        return n


assert after_lambda() == 1

isnone = lambda v: v is None


def if_after_lambda(a):
    if a:
        return "yes"
    elif a is not None:
        return "elif"
    return "no"


assert [if_after_lambda(x) for x in (5, 0, None)] == ["yes", "elif", "no"]

chain = lambda v, lo, hi: lo <= v < hi


def ternary(a, b, c):
    return "t" if a else ("b" if b and c else "f")


assert [ternary(1, 0, 0), ternary(0, 1, 1), ternary(0, 1, 0)] == ["t", "b", "f"]

big = lambda v: v > 0.5


def and_or(a, b, c):
    if a and b or c:
        return 1
    return 0


assert [and_or(1, 0, 0), and_or(1, 1, 0), and_or(0, 1, 5)] == [0, 1, 1]

ne = lambda v: v != 3


def asserts(a):
    assert a, "empty"
    return a


assert asserts([1]) == [1]




def outer_def(a, b):
    out = []

    def k(v):
        return v < 2

    if a:
        out.append("if")
    k2 = lambda v: v < 2
    while a:
        out.append("while")
        break
    k3 = [v < 2 for v in (1, 2)]
    if b:
        out.append("b")
    elif a:
        out.append("elif")
    k4 = lambda v: v is None
    out.append("t" if a else "f")
    k5 = lambda v: 1 < v < 5
    out.append((a and b, a or b))
    k6 = list(v < 2 for v in (1, 2))
    assert a or b
    x = a if (lambda v: v < 2)(1) else b
    out.append(x)
    if (lambda v: v < 2)(5) or b:
        out.append("bad")
    if a and (lambda v: v < 2)(1):
        out.append("both")
    while a < 3 and (lambda v: v is not None)(a):
        a += 1
    out.append(a)
    return out, [k(1), k2(3), k3, k4(None), k5(3), k6]


got, more = outer_def(1, 0)
assert got[:4] == ["if", "while", "elif", "t"] and list(got[4]) == [0, 1] and got[5:] == [1, "both", 3], got
assert more == [True, False, [True, False], True, True, [True, False]]


class Shape:
    def small(self, v):
        return v < 2

    def loop(self):
        n = 0
        while True:
            n += 1
            return n

    def none(self, v):
        return v is None

    def flag(self, v):
        if v:
            return "yes"
        return "no"


s = Shape()
assert [s.loop(), s.flag(1), s.flag(None), s.flag("")] == [1, "yes", "no", "no"]


# a lambda whose parameter has the register of the local it is assigned to
def apply_twice():
    run = lambda g: [g(1), g(2), g(3)]
    return run(lambda n: n * 10)


assert apply_twice() == [10, 20, 30]


# `+=` with a tuple makes a new one, with a list it is in place: not mixed up from one function to the next
def pair(p, q):
    s = []
    r = s
    t = (p, q)
    return t


def extend(p, q):
    s = []
    r = s
    s += [p, q]
    return r


assert extend(1, 2) == [1, 2]


# an expression default is compiled in the function that holds the def
def defaults(a, b):
    def inner(x, y=a if a > b else b, z=[a < 2]):
        if x:
            return y
        return z

    return inner(1), inner(0)


assert list(defaults(3, 4)) == [4, [False]]
print("ok")
