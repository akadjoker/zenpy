# hash(): equality only, never the numbers
print(hash(5) == hash(5), hash(5) == hash(6), hash(True) == hash(1), hash(0) == hash(False))
print(hash(1.0) == hash(1), hash(2.5) == hash(2.5), hash(-3.0) == hash(-3))
print(hash("ab") == hash("ab"), hash("ab") == hash("a" + "b"), hash("") == hash(""))
print(hash(None) == hash(None))
print(hash((1, 2)) == hash((1, 2)), hash((1, (2, 3))) == hash((1, (2, 3))), hash(()) == hash(()))
print(isinstance(hash("x"), int), isinstance(hash((1, 2)), int), isinstance(hash(1.5), int))

class Cell:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __eq__(self, o):
        return self.x == o.x and self.y == o.y
    def __hash__(self):
        return hash((self.x, self.y))

a, b, c = Cell(1, 2), Cell(1, 2), Cell(2, 1)
print(hash(a) == hash(b), a == b, hash(a) == hash(Cell(1, 2)))
seen = {}
for cell in [a, b, c, Cell(2, 1)]:
    seen[cell] = seen.get(cell, 0) + 1
print(len(seen), seen[Cell(1, 2)], seen[Cell(2, 1)])
print(len({Cell(0, 0), Cell(0, 0), Cell(1, 1)}))

class Key:
    def __init__(self, name):
        self.name = name
    def __eq__(self, o):
        return self.name == o.name
    def __hash__(self):
        return hash(self.name)

print(hash(Key("a")) == hash(Key("a")), Key("a") in {Key("a"): 1})

class Plain:
    pass

p, q = Plain(), Plain()
print(hash(p) == hash(p), hash(p) == hash(q))

for bad in [{}, {1: 2}, set(), {1, 2}]:
    try:
        hash(bad)
        print("hashed")
    except TypeError:
        print("TypeError")

try:
    hash((1, {}))
except TypeError:
    print("TypeError nested")

class NoHash:
    def __eq__(self, o):
        return True

try:
    hash(NoHash())
    print("hashed")
except TypeError:
    print("TypeError eq without hash")

class Wrong:
    def __hash__(self):
        return "x"

try:
    hash(Wrong())
    print("hashed")
except TypeError:
    print("TypeError wrong return")

class Boom:
    def __hash__(self):
        raise ValueError("no hash")

try:
    hash(Boom())
except ValueError as e:
    print("ValueError", e)

after = {1: "a", "k": "b"}
print(after[1], after["k"], len(after))
print(hash(len) == hash(len))
