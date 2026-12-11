# J47: random.getstate() / setstate(), on Random instances and the module. The state has CPython's layout
# (3, 624 words + index, gauss_next) and survives a JSON round trip; the numbers after it are CPython's.
import random
import json

r = random.Random(42)
for _ in range(10):
    r.random()
r.gauss(0, 1)
st = r.getstate()
a = [r.randint(0, 1000) for _ in range(5)] + [round(r.gauss(0, 1), 12)]
assert a == [27, 574, 203, 733, 665, 1.163558686599]
assert st[0] == 3 and len(st[1]) == 625 and st[1][-1] == 24 and st[2] is not None
back = json.loads(json.dumps(st))
r2 = random.Random(1)
r2.setstate((back[0], tuple(back[1]), back[2]))
assert [r2.randint(0, 1000) for _ in range(5)] + [round(r2.gauss(0, 1), 12)] == a

random.seed(5)
s0 = random.getstate()
x = random.random()
random.setstate(s0)
assert x == random.random() and "%.12f" % x == "0.622901694890"


def bad(state):
    try:
        random.Random().setstate(state)
    except ValueError:
        return "ValueError"
    return "accepted"


assert bad((3, (1, 2), None)) == "ValueError"
assert bad((3, tuple([0] * 624 + [700]), None)) == "ValueError"
print("ok")
