# Random work on deques, the same in python3 and in zen (both make the same random numbers from a seed).
#   edge_deque_random.py [first seed] [seeds] [steps]
import random
import sys
from collections import deque


def arg(i, default):
    return int(sys.argv[i]) if len(sys.argv) > i else default


VALUES = [0, 1, 2, 3, 4, 1.5, True, "a", "bc", "", None, [1, 2], [1], -7, 2.0]


def value(r):
    return VALUES[r.randrange(len(VALUES))]


def values(r, most=6):
    return [value(r) for i in range(r.randrange(most))]


def gen(items):
    for x in items:
        yield x


def source(r, d):
    kind = r.randrange(6)
    if kind == 0:
        return d
    if kind == 1:
        return gen(values(r))
    if kind == 2:
        return "word"[: r.randrange(5)]
    if kind == 3:
        return deque(values(r), 3)
    return values(r, 12)


def loop(r, d):
    # a walk with a change in the middle
    at = r.randrange(4)
    what = r.randrange(6)
    seen = 0
    for x in d:
        if seen == at:
            if what == 0:
                d.append(1)
            elif what == 1:
                d.rotate(r.randrange(-2, 3))
            elif what == 2:
                d.reverse()
            elif what == 3 and d:
                d.append(d.popleft())
            elif what == 4 and d:
                d[0] = 5
        seen += 1
    return seen


def step(r, d, other):
    op = r.randrange(32)
    if op < 4:
        return "append", d.append(value(r))
    if op < 7:
        return "appendleft", d.appendleft(value(r))
    if op < 9:
        return "pop", d.pop()
    if op < 11:
        return "popleft", d.popleft()
    if op == 11:
        return "extend", d.extend(source(r, d))
    if op == 12:
        return "extendleft", d.extendleft(source(r, d))
    if op == 13:
        return "rotate", d.rotate(r.randrange(-20, 21))
    if op == 14:
        return "reverse", d.reverse()
    if op == 15:
        return "insert", d.insert(r.randrange(-12, 13), value(r))
    if op == 16:
        return "remove", d.remove(value(r))
    if op == 17:
        return "index", d.index(value(r), r.randrange(-6, 7), r.randrange(-6, 20))
    if op == 18:
        return "count", d.count(value(r))
    if op == 19:
        return "in", value(r) in d
    if op < 22:
        return "get", d[r.randrange(-12, 13)]
    if op == 22:
        d[r.randrange(-12, 13)] = value(r)
        return "set", None
    if op == 23:
        return "+", d + other
    if op == 24:
        return "*", d * r.randrange(-1, 4)
    if op == 25:
        return "copy", d.copy()
    if op == 26:
        return "==", [d == other, d == d.copy(), d != other]
    if op == 27:
        return "order", [d < other, d <= other, d > other, d >= other]
    if op == 28:
        return "loop", loop(r, d)
    if op == 29:
        return "len", [len(d), d.maxlen, bool(d)]
    if op == 30 and r.randrange(6) == 0:
        return "clear", d.clear()
    return "list", list(d)


def run(seed, steps):
    r = random.Random(seed)
    limits = [None, None, 0, 1, 5, 8, 17]
    pool = [deque(values(r), limits[r.randrange(7)]) for i in range(4)]
    for i in range(steps):
        d = pool[r.randrange(4)]
        other = pool[r.randrange(4)]
        try:
            name, got = step(r, d, other)
            print(name, got, d)
        except Exception as e:
            text = str(e)
            if "not supported between" in text:
                text = "order"
            print(type(e).__name__, text, d)
        if len(d) > 40:
            d.clear()
        if r.randrange(60) == 0:
            pool[r.randrange(4)] = deque(values(r, 20), limits[r.randrange(7)])


for seed in range(arg(1, 1), arg(1, 1) + arg(2, 4)):
    run(seed, arg(3, 1500))
