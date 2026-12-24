# J62 B: the in-place methods, and @.
class Bag:
    def __init__(self, items):
        self.items = items

    def __iadd__(self, o):
        self.items.append(o)
        return self

    def __isub__(self, o):
        self.items.remove(o)
        return self

    def __ior__(self, o):
        self.items += [o, o]
        return self

    def __add__(self, o):
        return Bag(self.items + [o])

    def __matmul__(self, o):
        return len(self.items) * o

    def __rmatmul__(self, o):
        return ["r", o]


b = Bag([1])
alias = b
b += 2
b |= 7
b -= 1
assert alias is b and b.items == [2, 7, 7]
c = b + 1
assert c is not b and c.items == [2, 7, 7, 1]
c += 5
assert c.items[-1] == 5
assert b @ 3 == 9 and 4 @ b == ["r", 4] and b @ 2 * 10 == 60


class Vec:
    def __init__(self, x):
        self.x = x

    def __mul__(self, k):
        return Vec(self.x * k)

    __rmul__ = __mul__

    def __imul__(self, k):
        self.x *= k
        return self


v = w = Vec(2)
v *= 3
assert w.x == 6 and (2 * v).x == 12 and (v * 2).x == 12


class Owner:
    def __init__(self):
        self.bag = Bag([])
        self.bags = {"k": Bag([0])}

    def fill(self):
        self.bag += 1
        self.bags["k"] += 2


o = Owner()
o.fill()
assert o.bag.items == [1] and o.bags["k"].items == [0, 2]
three = 3
try:
    three @ 4
    assert False
except TypeError as e:
    assert str(e) == "unsupported operand type(s) for @: 'int' and 'int'"
print("ok")
