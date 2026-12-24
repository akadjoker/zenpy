# J62 B2, B3, B9: generator expressions anywhere, yield a, b, yield from, send, close, `in` a generator.
xs = [1, 2, 3, 4]
g = (x * 2 for x in xs if x > 1)
assert next(g) == 4 and list(g) == [6, 8]
assert next((x for x in xs if x > 9), None) is None and next((x for x in xs if x > 2), None) == 3
assert ", ".join(str(x) for x in xs) == "1, 2, 3, 4"
assert max((x % 3 for x in xs), default=0) == 2 and sum((x for x in xs), 10) == 20
parts = [[x, y] for x in range(2) for y in (z + x for z in range(2))]
assert parts == [[0, 0], [0, 1], [1, 1], [1, 2]]


def pairs(n):
    for i in range(n):
        yield i, i * i


assert [a + b for a, b in pairs(4)] == [0, 2, 6, 12]


def inner(n):
    got = yield n
    yield got
    return "done"


def outer():
    r = yield from inner(1)
    yield r
    yield from [7, 8]
    yield from (x for x in "ab")


o = outer()
assert next(o) == 1 and o.send("s") == "s" and list(o) == ["done", 7, 8, "a", "b"]


def average():
    total, n, mean = 0, 0, None
    while True:
        v = yield mean
        total += v
        n += 1
        mean = total / n


a = average()
next(a)
assert a.send(10) == 10.0 and a.send(20) == 15.0
a.close()
try:
    a.send(1)
    assert False
except StopIteration:
    pass


def walk(tree):
    if tree:
        yield from walk(tree[0])
        yield tree[1]
        yield from walk(tree[2])


assert list(walk(((None, 1, None), 2, (None, 3, None)))) == [1, 2, 3]
n = (x for x in range(10))
assert 3 in n and next(n) == 4 and 99 not in n
t = 1, 2
one = 5,
assert list(t) == [1, 2] and len(one) == 1


def ret():
    return 1, 2


p = q = ret()
assert list(p) == [1, 2]
for v in 1, 2, 3:
    last = v
assert last == 3
print("ok")
