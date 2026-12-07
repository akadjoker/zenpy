# Arguments a method of str/list/dict/set or a module function does not take are a TypeError, never ignored.
import math
import random
import os
import time
import json

def te(f):
    try:
        f()
    except TypeError:
        return True
    return False

s = "abc"
xs = [3, 1, 2]
d = {"a": 1}
t = {1, 2}
r = random.Random(7)

bad = [
    lambda: s.upper(1), lambda: s.lower(1), lambda: s.title(0), lambda: s.capitalize(1), lambda: s.swapcase(1),
    lambda: s.strip("a", "b"), lambda: s.lstrip("a", "b"), lambda: s.rstrip("a", "b"), lambda: s.isdigit(1),
    lambda: s.isalpha(1), lambda: s.isspace(1), lambda: s.replace("a", "b", 1, 2), lambda: s.zfill(5, "x"),
    lambda: s.center(5, " ", 1), lambda: s.ljust(5, " ", 1), lambda: s.rjust(5, " ", 1), lambda: s.partition("b", 1),
    lambda: s.rpartition("b", 1), lambda: s.find("a", 0, 1, 2), lambda: s.index("a", 0, 1, 2),
    lambda: xs.pop(0, 1), lambda: xs.reverse(1), lambda: xs.clear(1), lambda: xs.copy(1), lambda: xs.sort(None),
    lambda: xs.sort(1, 2),
    lambda: d.get("a", 0, 1), lambda: d.keys(1), lambda: d.values(1), lambda: d.items(1), lambda: d.clear(1),
    lambda: d.copy(1), lambda: d.pop("a", 0, 1), lambda: d.setdefault("a", 0, 1),
    lambda: t.copy(1), lambda: t.clear(1), lambda: t.symmetric_difference({1}, {2}),
    lambda: math.sqrt(4, 1), lambda: math.floor(1.5, 2), lambda: math.sin(1, 2), lambda: math.atan2(1, 2, 3),
    lambda: math.log(1, 2, 3), lambda: math.hypot(1, 2) if False else math.pow(2, 3, 5),
    lambda: random.random(1), lambda: random.randint(1, 2, 3), lambda: random.uniform(1, 2, 3),
    lambda: random.choice(xs, 1), lambda: random.shuffle(xs, 1), lambda: r.randint(1, 2, 3), lambda: r.random(1),
    lambda: random.randrange(1, 9, 1, 2), lambda: random.sample(xs, 1, 2),
    lambda: os.getcwd(1), lambda: time.time(1), lambda: json.loads("1", 2),
]
for i, f in enumerate(bad):
    assert te(f), "case %d" % i

# nothing above changed the receivers, and the full signatures still work
assert xs == [3, 1, 2] and d == {"a": 1} and t == {1, 2}
assert "abc".replace("a", "b", 1) == "bbc" and "7".zfill(3) == "007" and "a".center(3, "-") == "-a-"
assert " x ".strip() == "x" and "xxa".lstrip("x") == "a" and "abca".find("a", 1) == 3
assert d.get("z", 5) == 5 and d.setdefault("a", 9) == 1 and d.pop("zz", 3) == 3
assert t.union([3], [4]) == {1, 2, 3, 4} and t.symmetric_difference({2, 3}) == {1, 3}
assert t.intersection({1, 2}, {2}) == {2} and t.difference() == {1, 2}
ys = [2, 1]
ys.sort(key=lambda v: -v)
assert ys == [2, 1] and ys.pop(0) == 2 and ys.pop() == 1
assert math.log(8, 2) == 3 and r.randint(4, 4) == 4 and random.randrange(2, 3, 1) == 2
assert json.loads("[1]") == [1]
print("ok")
