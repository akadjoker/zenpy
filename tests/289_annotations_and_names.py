# Annotations of any form, `_` as a parameter, a tuple in an f-string, a dataclass in a class body
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable, Literal


def f(a: (int, float), b: int or None = 2, *c: "int | str", d: Literal["x", "y"] = "x", **e: dict[str, int]) -> (int, str):
    return a, b, c, d, e


assert f(1) == (1, 2, (), "x", {}) and f(1, 3, 4, d="y", z=5) == (1, 3, (4,), "y", {"z": 5})


class Cache:
    kind: dict[str, Any] | None = None
    size: "int" = 3
    pair: (int, int) = (1, 2)

    @classmethod
    def make(cls: type[Cache], size: int = 128) -> Callable[[int], Cache]:
        def inner(_: int) -> Cache:
            made = cls()
            made.size = size
            return made
        return inner

    def scale(self: Cache, by: float = 2.0) -> float:
        return self.size * by


assert Cache.make(5)(0).size == 5 and Cache().scale() == 6.0 and Cache.pair == (1, 2)

pick = lambda _: 7
second = lambda _, x: x
rest = lambda *_: len(_)
assert pick(1) == 7 and second(1, 2) == 2 and rest(1, 2, 3) == 3


def ignore(_, value=1, **_kw):
    return value


assert ignore(0) == 1 and ignore(0, value=4) == 4

shape = (2, 3, 4)
assert f"{shape[0], shape[1]}" == "(2, 3)" and f"[{1, 'a'}]" == "[(1, 'a')]"


class Deque:
    @dataclass
    class _Node:
        """One value."""

        val: Any = None
        next_node: Deque._Node | None = None
        prev_node: Deque._Node | None = None

    def __init__(self, items=()):
        self.front: Deque._Node | None = None
        self.back: Any = None
        for x in items:
            node = self._Node(x)
            if self.back:
                node.prev_node = self.back
                self.back.next_node = node
            else:
                self.front = node
            self.back = node

    def __iter__(self):
        node = self.front
        while node is not None:
            yield node.val
            node = node.next_node


assert list(Deque([1, 2, 3])) == [1, 2, 3] and Deque._Node(1) == Deque._Node(1) != Deque._Node(2)


@dataclass
class Link:
    data: int
    next_node: Link | None = None


a = Link(1)
a.next_node = Link(1, a)     # two that hold each other: equal only through `is`, as the tuples Python compares
assert a == a and not (Link(1, a) == Link(2, a)) and Link(1, a) == Link(1, a)
nan = float("nan")


@dataclass
class Reading:
    value: float


assert Reading(nan) == Reading(nan) and Reading(1.0) != Reading(nan)
print("ok")
