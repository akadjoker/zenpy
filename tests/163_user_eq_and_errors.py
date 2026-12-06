# a user __eq__ inside lists, and the errors a wrong operand gives (the CPython differential is tests/diff/33)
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
assert Cell(1, 0) in path and Cell(5, 5) not in path
assert path.index(Cell(1, 1)) == 2 and path.count(Cell(0, 0)) == 1 and path.count(Cell(9, 9)) == 0
assert path == [Cell(0, 0), Cell(1, 0), Cell(1, 1)] and path != [Cell(0, 0)]
assert Cell(1, 0) in (Cell(1, 0), Cell(2, 2)) and path[1] in path
n = 0
try:
    path.index(Cell(7, 7))
except ValueError:
    n += 1
assert n == 1

class Boom:
    def __eq__(self, o):
        raise KeyError("boom")

for fn in (lambda: Boom() in [Boom(), Boom()], lambda: [Boom()].count(Boom()), lambda: [Boom()] == [Boom()]):
    try:
        fn()
        assert False
    except KeyError:
        pass
d = {}
d[1] = 2
d["k"] = 3
assert len(d) == 2

def raises(fn, kind):
    try:
        fn()
    except kind:
        return True
    return False

assert raises(lambda: None << 1, TypeError) and raises(lambda: ~None, TypeError) and raises(lambda: "a" >> 1, TypeError)
assert raises(lambda: 1 << "a", TypeError) and raises(lambda: ~1.5, TypeError) and raises(lambda: 1.5 << 1, TypeError)
assert ~5 == -6 and 1 << 4 == 16 and -16 >> 2 == -4 and True << 2 == 4 and ~True == -2

items = [10, 20, 30, 40]
assert raises(lambda: items[:len(items) / 2], TypeError) and raises(lambda: items[1.5:3], TypeError)
assert raises(lambda: items["a":3], TypeError) and raises(lambda: "hello"[1.5:3], TypeError)
assert items[:2] == [10, 20] and items[1:] == [20, 30, 40] and items[::2] == [10, 30] and items[-2:] == [30, 40]
assert "hello"[1:3] == "el" and items[None:2] == [10, 20]

assert raises(lambda: "%s" % (1, 2), TypeError) and raises(lambda: "%s %s" % (1, 2, 3), TypeError)
assert raises(lambda: "abc" % 5, TypeError) and raises(lambda: "%d" % (1, 2), TypeError)
assert "%s-%s" % (1, 2) == "1-2" and "%d%%" % 50 == "50%" and "%s" % "x" == "x"

log = []
try:
    v = math.factorial(-1)
    log.append("after")
except ValueError:
    log.append("caught")
try:
    math.isqrt(-4)
    log.append("after")
except ValueError:
    log.append("caught")
assert log == ["caught", "caught"] and math.sqrt(16) == 4.0

try:
    assert 1 > 2
    log.append("no")
except AssertionError:
    log.append("assert")
try:
    assert 1 > 2, "msg"
except AssertionError as e:
    assert str(e) == "msg"
try:
    {"a": 1}.pop("zz")
    log.append("no")
except KeyError as e:
    assert e.args[0] == "zz"
try:
    {1, 2}.remove(9)
    log.append("no")
except KeyError as e:
    assert e.args[0] == 9
assert raises(lambda: json.loads("{bad"), ValueError) and raises(lambda: json.dumps(Cell(1, 1)), TypeError)
assert log == ["caught", "caught", "assert"]
def two(a, b):
    return a
class Holder:
    def one(self, a):
        return a
assert raises(lambda: two(1), TypeError) and raises(lambda: two(1, 2, 3), TypeError) and raises(lambda: Holder().one(), TypeError)
assert two(1, 2) == 1 and Holder().one(5) == 5
print("ok")
