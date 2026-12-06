# hash(): equal values hash equal; dict, set and eq-without-hash are unhashable.
assert hash(5) == hash(5) and hash(5) != hash(6)
assert hash(True) == hash(1) and hash(False) == hash(0) and hash(1.0) == hash(1) and hash(-3.0) == hash(-3)
assert hash("ab") == hash("a" + "b") and hash(None) == hash(None)
assert isinstance(hash("x"), int) and isinstance(hash(2.5), int) and isinstance(hash((1, 2)), int)
assert hash((1, 2)) == hash((1, 2)) and hash((1, (2, 3))) == hash((1, (2, 3))) and hash(()) == hash(())
assert hash((1, 2)) != hash((2, 1))
# a list is the tuple it stands for in zen, so it hashes by value
assert hash([1, 2]) == hash((1, 2))

class Cell:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __eq__(self, o):
        return self.x == o.x and self.y == o.y
    def __hash__(self):
        return hash((self.x, self.y))

assert hash(Cell(1, 2)) == hash(Cell(1, 2))
visits = {}
for c in [Cell(1, 2), Cell(1, 2), Cell(2, 1), Cell(2, 1), Cell(0, 0)]:
    visits[c] = visits.get(c, 0) + 1
assert len(visits) == 3 and visits[Cell(1, 2)] == 2 and visits[Cell(0, 0)] == 1
assert len({Cell(0, 0), Cell(0, 0), Cell(1, 1)}) == 2

class Plain:
    pass

p, q = Plain(), Plain()
assert hash(p) == hash(p) and hash(p) != hash(q)

class Holder:
    def __init__(self, cell, tag):
        self.cell = cell
        self.tag = tag
    def __eq__(self, o):
        return self.cell == o.cell and self.tag == o.tag
    def __hash__(self):
        return hash((self.cell, self.tag))

assert hash(Holder(Cell(1, 1), "a")) == hash(Holder(Cell(1, 1), "a"))
assert len({Holder(Cell(1, 1), "a"), Holder(Cell(1, 1), "a")}) == 1

n = 0
for bad in [{}, {1: 2}, set(), {1, 2}, (1, {}), [1, [set()]]]:
    try:
        hash(bad)
    except TypeError as e:
        assert "unhashable" in str(e)
        n += 1
assert n == 6

class NoHash:
    def __eq__(self, o):
        return True

try:
    hash(NoHash())
    assert False
except TypeError:
    pass

class Wrong:
    def __hash__(self):
        return "x"

try:
    hash(Wrong())
    assert False
except TypeError:
    pass

class Boom:
    def __hash__(self):
        raise ValueError("no hash")

for i in range(3):
    try:
        hash(Boom())
        assert False
    except ValueError:
        pass
    try:
        hash((1, Boom()))
        assert False
    except ValueError:
        pass
    d = {}
    d[i] = i
    d["k"] = 1
    assert len(d) == 2

print("ok")
