# J55, from tests/manual/dungeon: `+` with an object, int as a value, File.readline / writelines,
# json.JSONDecodeError, trailing comma after the base class. Runs the same under python3.
import json
import os

class Plain:
    pass

class Deck:
    def __iter__(self):
        yield "ace"

def add(a, b):
    return a + b

def fails(a, b):
    try:
        add(a, b)
    except TypeError:
        return True
    return False

p = Plain()
for other in (0, 1.5, None, [1, 2], {"a": 1}, Plain()):
    assert fails(p, other) and fails(other, p)

def plus_small(x):
    return x + 1

def plus_big(x):
    return x + 1000

def small_plus(x):
    return 7 + x

for f in (plus_small, plus_big, small_plus):
    try:
        f(p)
        assert False
    except TypeError:
        pass

total = 3
try:
    total += p
except TypeError:
    pass
assert total == 3

# a `+=` that fails leaves the list as it was
hand = ["joker"]
other_name = hand
try:
    hand += Plain()
    assert False
except TypeError:
    pass
assert hand == ["joker"] and other_name == ["joker"]

class Vec:
    def __init__(self, x):
        self.x = x
    def __add__(self, o):
        return Vec(self.x + (o.x if isinstance(o, Vec) else o))
    def __radd__(self, o):
        return Vec(self.x + o)
assert (Vec(1) + Vec(2)).x == 3 and (Vec(1) + 1).x == 2 and (5 + Vec(1)).x == 6 and (Vec(1) + 1000).x == 1001

# int as a value
assert list(map(int, ["1", "2"])) == [1, 2]
assert sorted(["10", "9", "8"], key=int) == ["8", "9", "10"]
assert max(["10", "9"], key=int) == "10" and min(["10", "9"], key=int) == "9"
xs = ["3", "20", "1"]
xs.sort(key=int)
assert xs == ["1", "3", "20"]
x, y = map(int, "3,4".split(","))
assert (x, y) == (3, 4)
assert int() == 0 and int("ff", 16) == 255 and int("ff", base=16) == 255 and int(3.9) == 3
try:
    int("1", 10, 3)
    assert False
except TypeError:
    pass

# File.readline and File.writelines
name = "_t231.tmp"
with open(name, "w") as f:
    f.writelines(["one\n", "two\n", "", "no end"])
    f.writelines(s for s in ["!", "\n", "\n", "last"])
with open(name) as f:
    assert f.readline() == "one\n"
    assert f.readline(2) == "tw"
    assert f.readline(0) == ""
    assert f.readline(-1) == "o\n"
    assert f.readline() == "no end!\n"
    assert f.readline() == "\n"
    assert f.readline(100) == "last"
    assert f.readline() == "" and f.readline() == ""
with open(name) as f:
    count = 0
    line = f.readline()
    while line:
        count += 1
        line = f.readline()
    assert count == 5
    f.readline()
with open(name) as f:
    f.readline()
    assert f.read() == "two\nno end!\n\nlast"
with open(name) as f:
    try:
        f.writelines(["x"])
        assert False
    except OSError:
        pass
with open(name, "w") as f:
    try:
        f.writelines(["a", 1, "b"])
        assert False
    except TypeError:
        pass
    try:
        f.writelines(5)
        assert False
    except TypeError:
        pass
    try:
        f.readline()
        assert False
    except OSError:
        pass
f = open(name)
f.close()
try:
    f.readline()
    assert False
except ValueError:
    pass
with open(name, "w") as f:
    f.write("a" * 5000 + "\n" + "b" * 3)
with open(name) as f:
    assert len(f.readline()) == 5001 and f.readline() == "bbb"
os.remove(name)

# json.JSONDecodeError
for bad in ("{bad", "[1,", "nope"):
    try:
        json.loads(bad)
        assert False
    except json.JSONDecodeError as e:
        assert isinstance(e, ValueError)
from json import JSONDecodeError
try:
    json.loads("{")
    assert False
except JSONDecodeError:
    pass

# a comma after the only base
class Child(Vec,):
    pass
assert Child(4).x == 4 and isinstance(Child(1), Vec)
print("ok")
