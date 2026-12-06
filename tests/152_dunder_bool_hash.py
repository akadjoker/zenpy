# __bool__ and __len__ in `if obj:`; __hash__ and __eq__ for dict and set keys.
class Flag:
    def __init__(self, on):
        self.on = on
    def __bool__(self):
        return self.on

class Bag:
    def __init__(self, n):
        self.items = list(range(n))
    def __len__(self):
        return len(self.items)

class Plain:
    pass

class Both:
    def __bool__(self):
        return True
    def __len__(self):
        return 0

class Child(Flag):
    pass

def truth(x):
    if x:
        return "yes"
    return "no"

assert truth(Flag(True)) == "yes" and truth(Flag(False)) == "no"
assert truth(Bag(0)) == "no" and truth(Bag(3)) == "yes"
assert truth(Plain()) == "yes"
assert truth(Both()) == "yes"
assert truth(Child(False)) == "no" and truth(Child(True)) == "yes"
assert bool(Flag(False)) is False and bool(Bag(2)) is True and bool(Plain()) is True
assert (not Flag(False)) is True and (not Bag(1)) is False
assert (Flag(False) or "fallback") == "fallback"
assert (Flag(True) and "both") == "both"
assert len([v for v in [Flag(True), Flag(False), Bag(0), Bag(1)] if v]) == 2
assert any([Flag(False), Bag(0)]) is False and all([Flag(True), Bag(1)]) is True
n = 0
b = Bag(3)
while b:
    b.items.pop()
    n += 1
assert n == 3

try:
    class BadBool:
        def __bool__(self):
            return 5
    if BadBool():
        pass
    assert False
except TypeError:
    pass

class Cell:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __eq__(self, o):
        return self.x == o.x and self.y == o.y
    def __hash__(self):
        return self.x * 1000 + self.y

seen = {}
seen[Cell(1, 2)] = "a"
seen[Cell(1, 2)] = "b"
seen[Cell(3, 4)] = "c"
assert len(seen) == 2
assert seen[Cell(1, 2)] == "b"
assert Cell(3, 4) in seen and Cell(9, 9) not in seen

cells = {Cell(0, 0), Cell(0, 0), Cell(1, 1)}
assert len(cells) == 2
cells.add(Cell(1, 1))
assert len(cells) == 2
cells.discard(Cell(0, 0))
assert len(cells) == 1

path = {}
for x, y in [(0, 0), (1, 0), (1, 0), (2, 0)]:
    c = Cell(x, y)
    path[c] = path.get(c, 0) + 1
assert path[Cell(1, 0)] == 2 and len(path) == 3

class Id:
    pass
i1, i2 = Id(), Id()
d = {i1: 1}
assert i1 in d and i2 not in d

class Mod(Cell):
    pass
assert {Mod(1, 1): 5}[Cell(1, 1)] == 5

class Bad:
    def __hash__(self):
        raise ValueError("no hash")
    def __bool__(self):
        raise KeyError("no truth")
caught = 0
try:
    d = {}
    d[Bad()] = 1
except ValueError:
    caught += 1
try:
    {1, 2}.add(Bad())
except ValueError:
    caught += 1
try:
    if Bad():
        pass
except KeyError:
    caught += 1
assert caught == 3
print("ok")
