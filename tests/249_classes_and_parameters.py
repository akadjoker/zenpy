# J62 B6, B7: dotted parents, object, keyword-only parameters, generic classes.
import collections
from abc import ABC, abstractmethod


class Tally(collections.Counter):
    def top(self):
        return self.most_common(1)[0][0]


assert Tally("abca").top() == "a"


class Shape(ABC):
    @abstractmethod
    def area(self):
        ...

    def twice(self):
        return self.area() * 2


class Square(Shape):
    def __init__(self, s):
        self.s = s

    def area(self):
        return self.s ** 2


class Base(object):
    tag = "b"

    def who(self):
        return type(self).__name__ + self.tag


class Stack[T]:
    def __init__(self):
        self.items: list[T] = []

    def push(self, x: T) -> None:
        self.items.append(x)


assert Square(3).twice() == 18 and Base().who() == "Baseb" and Base().__class__.__name__ == "Base"
s = Stack[int]()
s.push(4)
assert s.items == [4]


def first[T](xs: list[T]) -> T:
    return xs[0]


assert first([7, 8]) == 7


def show(*words, sep="-", end="."):
    return sep.join(words) + end


def strict(a, *, flag):
    return [a, flag]


assert show("a", "b") == "a-b." and show("a", "b", sep="+") == "a+b." and strict(1, flag=2) == [1, 2]
opts = {"sep": "/", "end": "!"}
assert show(*["x", "y"], **opts) == "x/y!"
late = strict
try:
    late(1)
    assert False
except TypeError as e:
    assert str(e) == "strict() missing 1 required keyword-only argument: 'flag'"
try:
    late(1, 2, flag=3)
    assert False
except TypeError:
    pass


class M:
    def m(self, *xs, k=1):
        return len(xs) * k


assert M().m(1, 2, k=5) == 10 and (lambda *a, z=3: len(a) + z)(1) == 4
print("ok")
