# J47: the heapq module. The heap list holds its items in the same places as CPython's (same sift order);
# tuples compare item by item, instances through __lt__. Expected values from CPython.
import heapq
import random

rng = random.Random(7)
h = []
popped = []
for step in range(3000):
    op = rng.randint(0, 9)
    if op < 5 or not h:
        heapq.heappush(h, (rng.randint(0, 50), rng.randint(0, 3), "n%d" % step))
    elif op < 7:
        popped.append(heapq.heappop(h))
    elif op < 8:
        popped.append(heapq.heapreplace(h, (rng.randint(0, 50), 0, "r")))
    else:
        popped.append(heapq.heappushpop(h, (rng.randint(0, 50), 1, "p")))
assert len(h) == 913 and len(popped) == 1478
assert [list(t) for t in h[:4]] == [[23, 2, "n2994"], [31, 0, "r"], [24, 2, "n2996"], [31, 0, "r"]]
assert [list(t) for t in popped[-3:]] == [[11, 2, "n2988"], [13, 1, "p"], [23, 1, "p"]]

xs = [5, 3, 9, 1, 7, 2, 8, 6, 4, 0]
heapq.heapify(xs)
assert xs == [0, 1, 2, 4, 3, 9, 8, 6, 5, 7]
assert [heapq.heappop(xs) for _ in range(10)] == list(range(10))


class Task:
    def __init__(self, pri, name):
        self.pri = pri
        self.name = name

    def __lt__(self, other):
        return self.pri < other.pri


q = []
for i, p in enumerate([5, 1, 4, 1, 3, 9, 2]):
    heapq.heappush(q, Task(p, "t%d" % i))
assert [heapq.heappop(q).name for _ in range(7)] == ["t1", "t3", "t6", "t4", "t2", "t0", "t5"]

mx = []
for v in [3, 8, 1, 9, 4]:
    heapq.heappush(mx, -v)
assert [-heapq.heappop(mx) for _ in range(3)] == [9, 8, 4] and mx == [-3, -1]
assert heapq.heappushpop([], 4) == 4 and heapq.heappushpop([1], 4) == 1


def err(fn):
    try:
        fn()
    except IndexError:
        return "IndexError"
    except TypeError:
        return "TypeError"
    return "none"


assert err(lambda: heapq.heappop([])) == "IndexError"
assert err(lambda: heapq.heapreplace([], 1)) == "IndexError"
assert err(lambda: heapq.heappush("abc", 1)) == "TypeError"
assert err(lambda: heapq.heappush([1, 2], "a")) == "TypeError"
print("ok")
