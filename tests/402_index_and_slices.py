# __index__ in slices and range, a slice inside a tuple, unary plus, spread over a list its items change
from enum import IntEnum


class N(IntEnum):
    THREE = 3


class I:
    def __init__(self, n):
        self.n = n

    def __index__(self):
        return self.n


class M:
    def __getitem__(self, key):
        return key


class P:
    def __pos__(self):
        return "plus"


print([1, 2, 3, 4][:I(2)], "abcdef"[I(1):I(5):I(2)], (1, 2, 3)[I(-1):])
for i in range(N.THREE):
    print(i, end=" ")
for i in range(I(1), 7, I(3)):
    print(i, end=" ")
print()
for bad in (lambda: [1, 2][:"x"], lambda: +"x", lambda: +[1]):
    try:
        bad()
    except TypeError:
        print("TypeError")
try:
    for i in range("3"):
        pass
except TypeError as e:
    print(e)
print(M()[1:2, 3], M()[::2], [slice(1)], {"a": slice(None, 2)})
print(+P(), +5, +2.5, +True, +(-2**63))


class Item:
    def __init__(self, held):
        self.held = held

    def __str__(self):
        self.held.clear()
        return "item"


xs = []
xs += [Item(xs), "b", "c"]
print(*xs, sep="-")
print(len(xs))


def numbers():
    print("start")
    yield 1
    yield 2


print("first", *numbers(), "last")
s = 0, 1
s
1, 2
print("a"), print("b"),
