# obj.prop.x = v and obj[k].x = v change the object, and store nothing back; super() with no parent; object.__setattr__
from collections import Counter


class Config:
    def __init__(self):
        self.volume = 1


class Node:
    def __init__(self, parent=None):
        self.parent = parent
        self.color = 0

    @property
    def grandparent(self):      # no setter
        return self.parent.parent if self.parent else None

    def repaint(self):
        self.grandparent.color = 5
        self.grandparent.color += 1


root = Node()
leaf = Node(Node(root))
leaf.repaint()
leaf.grandparent.color += 2
assert root.color == 8


class Game:
    config = Config()

    def __init__(self):
        self._pos = Config()
        self.stores = 0

    @property
    def pos(self):
        return self._pos

    @pos.setter
    def pos(self, value):
        self.stores += 1
        self._pos = value


Game.config.volume = 7
Game.config.volume += 1
g = Game()
g.config.volume += 1
assert Game.config.volume == 9 and "config" not in g.__dict__
g.pos.volume = 4
g.pos.volume += 1
assert g.stores == 0 and g.pos.volume == 5
g.pos = Config()
assert g.stores == 1 and g.pos.volume == 1


class Board:
    def __init__(self):
        self.cells = [Config(), Config()]
        self.stores = 0

    def __getitem__(self, i):
        return self.cells[i]

    def __setitem__(self, i, value):
        self.stores += 1
        self.cells[i] = value


b = Board()
b[0].volume = 9
b[1].volume += 1
assert [c.volume for c in b.cells] == [9, 2] and b.stores == 0
b[1] = b[0]
assert b.stores == 1 and b.cells[1] is b.cells[0]


class ReadOnly:
    def __getitem__(self, key):
        return g.pos


ReadOnly()["a"].volume = 3
ReadOnly()["a"].volume += 1
assert g.pos.volume == 4


class Proxy:
    def __init__(self, target):
        self.target = target

    def __getattr__(self, name):
        return getattr(self.target, name)


p = Proxy(g)
p.pos.volume = 11
assert list(p.__dict__) == ["target"] and g.pos.volume == 11


class Named:
    def __init__(self, name):
        super().__init__()
        super().__setattr__("name", name)

    def __repr__(self):
        return "Named(" + self.name + ")"

    def __str__(self):
        return "<" + super().__str__() + ">"

    def __eq__(self, other):
        return super().__eq__(other) is True

    def __hash__(self):
        return super().__hash__()


n = Named("a")
assert str(n) == "<Named(a)>" and n == n and n != Named("a") and {n: 1}[n] == 1
object.__setattr__(n, "name", "b")
object.__setattr__(n, "extra", 1)
assert n.name == "b" and n.extra == 1 and object.__getattribute__(n, "name") == "b"
object.__delattr__(n, "extra")
assert not hasattr(n, "extra")
try:
    object.__getattribute__(n, "extra")
    assert False
except AttributeError as e:
    assert str(e) == "'Named' object has no attribute 'extra'"

marker = object()
assert {marker: 1}[marker] == 1 and marker != object() and marker == marker

c = Counter("aab")
c &= Counter("ab")
assert c == Counter("ab")
c |= Counter("zz")
assert c == Counter({"z": 2, "a": 1, "b": 1}) and -Counter({"a": -2, "b": 1}) == Counter({"a": 2})
print("ok")
