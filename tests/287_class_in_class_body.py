# A class written in the body of another
from dataclasses import dataclass
from enum import Enum, auto


class Node:         # the same name at module level is another class
    def __init__(self):
        self.value = "outside"


class LinkedList:
    class Node:
        __slots__ = ("value", "next")

        def __init__(self, value, next=None):
            self.value = value
            self.next = next

        def tail(self, *, steps=1):
            node = self
            for _ in range(steps):
                node = node.next
            return node

    class Empty(Exception):
        pass

    def __init__(self, items=()):
        self.head = None
        for x in reversed(list(items)):
            self.head = self.Node(x, next=self.head)

    def __iter__(self):
        node = self.head
        while node is not None:
            yield node.value
            node = node.next

    def pop(self):
        if self.head is None:
            raise self.Empty("nothing left")
        value, self.head = self.head.value, self.head.next
        return value


xs = LinkedList("abc")
assert list(xs) == ["a", "b", "c"] and Node().value == "outside"
assert isinstance(xs.head, LinkedList.Node) and not isinstance(xs.head, Node)
assert LinkedList.Node.__name__ == "Node" and xs.head.tail(steps=2).value == "c"
assert xs.pop() + xs.pop() + xs.pop() == "abc"
try:
    xs.pop()
    assert False
except LinkedList.Empty as e:
    assert str(e) == "nothing left"


class Game:
    class State(Enum):
        IDLE = auto()
        RUNNING = auto()

    class Base:
        def describe(self):
            return "base"

        def twice(self):
            return self.describe() * 2

    class Derived(Base):
        level = 3

        class Deep:
            number = 42

        def describe(self):
            return "derived+" + super().describe()

    default = State.IDLE
    names = [s.name for s in State]

    def __init__(self):
        self.state = self.default

    def start(self):
        self.state = Game.State.RUNNING
        return self


g = Game()
assert g.state is Game.State.IDLE and g.start().state is Game.State.RUNNING and Game.names == ["IDLE", "RUNNING"]
assert Game.Derived().describe() == "derived+base" and g.Derived().twice() == "derived+base" * 2
assert Game.Derived.Deep.number == 42 and Game.Derived.level == 3


class Shop:
    @dataclass
    class Item:
        name: str
        price: float = 1.5

    def __init__(self):
        self.items = [Shop.Item("tea"), Shop.Item("cup", price=4.0)]


assert Shop().items[1] == Shop.Item("cup", 4.0) and "tea" in repr(Shop().items[0])


def register(cls):
    cls.tag = "seen"
    return cls


class Outer:
    @register
    class Inner:
        tag = "no"


assert Outer.Inner.tag == "seen" and Outer().Inner().tag == "seen"


def inside_a_function():
    class Local:
        class Config:
            depth = 2

        def read(self):
            return self.Config.depth
    return Local().read()


assert inside_a_function() == 2
print("ok")
