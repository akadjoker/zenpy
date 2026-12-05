def check(got, want):
    if got != want:
        raise AssertionError("got " + repr(got) + " want " + repr(want))

def churn():
    for i in range(2000):
        s = "junk" + str(i) + "x" * 60

def fresh_key(v):
    k = "key-" + str(1000 + v) + "-" + "y" * 60
    churn()
    return k

xs = [(i * 37) % 101 for i in range(101)]
xs.sort(key=fresh_key)
check(xs, list(range(101)))
ys = [(i * 37) % 101 for i in range(101)]
check(sorted(ys, key=fresh_key), list(range(101)))

pairs = [(1, "a"), (2, "b"), (1, "c"), (2, "d"), (1, "e")]
xs = list(pairs)
xs.sort(key=lambda p: p[0], reverse=True)
check(xs, [(2, "b"), (2, "d"), (1, "a"), (1, "c"), (1, "e")])
check(sorted(pairs, key=lambda p: p[0], reverse=True), [(2, "b"), (2, "d"), (1, "a"), (1, "c"), (1, "e")])
check(sorted([1, 3, 2], reverse=True), [3, 2, 1])

class Boom:
    def __init__(self, n):
        self.n = n
    def __lt__(self, other):
        raise KeyError("boom")

for call in [0, 1]:
    items = [Boom(1), Boom(2), Boom(3)]
    caught = False
    try:
        if call == 0:
            items.sort()
        else:
            sorted(items)
    except KeyError:
        caught = True
    check(caught, True)
    check([b.n for b in items], [1, 2, 3])

def run_mutating(mutate):
    data = [5, 3, 8, 1, 9, 2]
    def key(v):
        mutate(data)
        churn()
        return v
    try:
        data.sort(key=key)
    except ValueError as e:
        return str(e)
    return "no error"

check(run_mutating(lambda d: d.clear()), "no error")
check(run_mutating(lambda d: d.append(1)), "list modified during sort")

data = [3, 1, 2]
seen = []
def spy(v):
    seen.append(len(data))
    return v
data.sort(key=spy)
check((seen, data), ([0, 0, 0], [1, 2, 3]))

def nested(v):
    inner = [3, 1, 2]
    inner.sort(key=fresh_key)
    check(inner, [1, 2, 3])
    return fresh_key(v)
outer = [5, 4, 6]
outer.sort(key=nested)
check(outer, [4, 5, 6])

def bad_key(v):
    if v == 2:
        raise KeyError("k")
    return v
data = [3, 2, 1]
try:
    data.sort(key=bad_key)
except KeyError:
    pass
check(data, [3, 2, 1])

calls = []
class Once:
    def __lt__(self, other):
        calls.append(1)
        raise KeyError("once")
for fn in [min, max, sorted]:
    del_count = len(calls)
    caught = False
    try:
        fn([Once(), Once(), Once()])
    except KeyError:
        caught = True
    check((caught, len(calls) - del_count), (True, 1))

words = ["bb", "a", "ccc"]
words.sort(key=len, reverse=True)
check(words, ["ccc", "bb", "a"])
check(sorted([3, 1, 2]), [1, 2, 3])
check(max([1, 5, 2]), 5)
big = [(i * 7919) % 5003 for i in range(5003)]
big.sort()
check(big, list(range(5003)))
big.sort(reverse=True)
check(big[:3], [5002, 5001, 5000])
mix = [3, 1.5, True, 2, 1.0, 0]
mix.sort()
check(str(mix), "[0, True, 1.0, 1.5, 2, 3]")
mix = [1, 1.0, True, 0]
mix.sort(reverse=True)
check(str(mix), "[1, 1.0, True, 0]")
names = ["bb", "a", "c", "ab", ""]
names.sort()
check(names, ["", "a", "ab", "bb", "c"])
names.sort(reverse=True)
check(names, ["c", "bb", "ab", "a", ""])
empty = []
empty.sort()
check(empty, [])
print("ok")
