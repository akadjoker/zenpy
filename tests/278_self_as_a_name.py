# `self` is a name like any other where no method has it as its receiver; class bodies on one line. From CPython.
class Point: x = 4; y = 5
class Code(Exception): code = 7


def shown(self, more=0):
    return self.x + more


assert shown(Point()) == 4 and shown(more=1, self=Point()) == 5 and Point.y == 5 and Code("m").code == 7


def make(x):
    self = Point()
    self.x = x
    self.extra = [x]
    self.extra += [1]
    return self


assert make(9).x == 9 and make(3).extra == [3, 1] and f"{make(2).x}" == "2"


class Box:
    @staticmethod
    def of(v):
        self = Box()
        self.v = v
        return self

    @classmethod
    def twice(cls, v):
        self = cls()
        self.v = v * 2
        return self

    def __init__(self):
        self.v = 0

    def get(self):
        def inner():
            return self.v

        class Local:
            def __init__(this, v):
                this.v = v

            def both(self, other):
                return self.v + other.v

        return inner() + Local(1).both(Local(self.v)) + self.v

    def later(self):
        return [self.v for _ in range(2)]


assert Box.of(5).get() == 16 and Box.twice(4).v == 8 and Box.of(1).later() == [1, 1]
self = 3
self += 1
assert self == 4 and [self for self in range(2)] == [0, 1]


def plus_one(fn):
    def inner(self, *args):
        return fn(self, *args) + 1
    return inner


class Deco:
    n = 1

    @plus_one
    def m(self, k=1):
        return self.n + k


assert Deco().m() == 3 and Deco().m(5) == 7
print("ok")
