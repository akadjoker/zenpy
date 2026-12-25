# Stack[int]() of a class with Generic, __class_getitem__, an alias made of collections.abc
from collections.abc import Callable, Iterator
from typing import Generic, TypeVar

T = TypeVar("T")
Handler = Callable[[int], str]
Rows = Iterator[int]


class Stack(Generic[T]):
    def __init__(self, *items):
        self.items = list(items)


assert Stack[int](1, 2).items == [1, 2]
Names = Stack[str]
assert Names("a").items == ["a"]


class Field:
    def __class_getitem__(cls, key):
        return (cls.__name__, key)


class Column:
    @classmethod
    def __class_getitem__(cls, key):
        return key * 2


assert Column[4] == 8
assert Field["x"] == ("Field", "x") and Field[1, 2] == ("Field", (1, 2))
print("ok")
