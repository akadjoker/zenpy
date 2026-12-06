# a list of value-type instances, and the errors a wrong operand gives
import math, json

class Cell:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __eq__(self, o):
        return self.x == o.x and self.y == o.y
    def __hash__(self):
        return hash((self.x, self.y))

path = [Cell(0, 0), Cell(1, 0), Cell(1, 1)]
print(Cell(1, 0) in path, Cell(5, 5) in path, Cell(5, 5) not in path)
print(path.index(Cell(1, 1)), path.count(Cell(0, 0)), path.count(Cell(9, 9)))
print(path == [Cell(0, 0), Cell(1, 0), Cell(1, 1)], path == [Cell(0, 0)], [Cell(1, 1)] != [Cell(1, 1)])
print(Cell(1, 0) in (Cell(1, 0), Cell(2, 2)), path[1] in path)
try:
    path.index(Cell(7, 7))
except ValueError:
    print("ValueError")

class Boom:
    def __eq__(self, o):
        raise KeyError("boom")

for fn in (lambda: Boom() in [Boom(), Boom()], lambda: [Boom()].count(Boom()), lambda: [Boom()] == [Boom()]):
    try:
        fn()
        print("no error")
    except KeyError:
        print("KeyError")
print({1: 2}[1], len({Cell(1, 1): 1}))

for bad in (lambda: None << 1, lambda: ~None, lambda: "a" >> 1, lambda: 1 << "a", lambda: ~1.5, lambda: 1.5 << 1):
    try:
        bad()
        print("no error")
    except TypeError:
        print("TypeError")
print(~5, 1 << 4, -16 >> 2, True << 2, ~True)

items = [10, 20, 30, 40]
for bad in (lambda: items[:len(items) / 2], lambda: items[1.5:3], lambda: items["a":3], lambda: "hello"[1.5:3]):
    try:
        bad()
        print("no error")
    except TypeError:
        print("TypeError")
print(items[:2], items[1:], items[::2], items[-2:], "hello"[1:3])

for fmt, arg in (("%s", (1, 2)), ("%s %s", (1, 2, 3)), ("abc", 5), ("%d", (1, 2))):
    try:
        print(fmt % arg)
    except TypeError:
        print("TypeError")
print("%s-%s" % (1, 2), "%d%%" % 50, "%5.1f|" % 2.25, "%s" % "x")

try:
    v = math.factorial(-1)
    print("after")
except ValueError:
    print("ValueError")
try:
    math.isqrt(-4)
    print("after")
except ValueError:
    print("ValueError")
print(math.sqrt(16), math.floor(2.5))

try:
    assert 1 > 2
except AssertionError:
    print("AssertionError")
try:
    assert 1 > 2, "msg"
except AssertionError as e:
    print("AssertionError", e)
try:
    {"a": 1}.pop("zz")
except KeyError as e:
    print("KeyError", e.args[0])
try:
    {1, 2}.remove(9)
except KeyError as e:
    print("KeyError", e.args[0])
try:
    json.loads("{bad")
except ValueError:
    print("ValueError json")
try:
    json.dumps(Cell(1, 1))
except TypeError:
    print("TypeError json")
