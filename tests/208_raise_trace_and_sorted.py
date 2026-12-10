# Caught exceptions keep their kind and message in a loop; sorted() shares list.sort (stable, keys, tuples)
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

xs = [1, 2, 3]
d = {}
kinds = []
def drop(k):
    del d[k]

for i in range(3):
    for f in [lambda: xs[10], lambda: 1 // (i - i), lambda: int("x" + str(i)), lambda: drop(i), lambda: [].pop()]:
        try:
            f()
        except Exception as e:
            kinds.append(type(e).__name__)
check(kinds, ["IndexError", "ZeroDivisionError", "ValueError", "KeyError", "IndexError"] * 3)

msgs = []
for i in range(3):
    try:
        raise ValueError("v" + str(i))
    except ValueError as e:
        msgs.append(str(e))
check(msgs, ["v0", "v1", "v2"])

def gen(n):
    for i in range(n):
        yield (i % 3, i)

check(sorted(gen(7)), [(0, 0), (0, 3), (0, 6), (1, 1), (1, 4), (2, 2), (2, 5)])
check(sorted(gen(7), key=lambda p: p[0]), [(0, 0), (0, 3), (0, 6), (1, 1), (1, 4), (2, 2), (2, 5)])
check(sorted(gen(7), key=lambda p: p[0], reverse=True), [(2, 2), (2, 5), (1, 1), (1, 4), (0, 0), (0, 3), (0, 6)])
check(sorted([("b", 2), ("a", 3), ("b", 1), ("a", 3, 0), ("", 9)]), [("", 9), ("a", 3), ("a", 3, 0), ("b", 1), ("b", 2)])
check(sorted([(1, 2.5), (1, 2), (0, True)]), [(0, True), (1, 2), (1, 2.5)])
check(sorted({3: 1, 1: 2}), [1, 3])
check(sorted("cab", reverse=True), ["c", "b", "a"])
check(sorted([]), [])

run = list(range(100)) + list(range(50))
check(sorted(run), sorted(run, key=lambda v: v))
check(sorted(run)[:4], [0, 0, 1, 1])
check((1, 2) < (1, 3), True)
check((1, 2) <= (1, 2), True)
check((1, "b") > (1, "a"), True)
check((1,) < (1, 0), True)
print("ok")
