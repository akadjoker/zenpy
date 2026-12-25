# Garbage in every shape while live objects are checked: cycles, closures, long lists, strings that grow, dicts that shrink.
class Node:
    def __init__(self, key, parent=None):
        self.key, self.parent, self.kids, self.tag = key, parent, [], str(key) * 3
        if parent: parent.kids.append(self)


def tree(depth, width, key=1, parent=None):
    n = Node(key, parent)
    if depth:
        for i in range(width): tree(depth - 1, width, key * width + i, n)
    return n


def check(n):
    assert n.tag == str(n.key) * 3
    for k in n.kids: assert k.parent is n
    return n.key + sum(check(k) for k in n.kids)


keep = []
for round in range(40):
    t = tree(4, 3)
    if round % 8 == 0: keep.append(t)
    for i in range(300): [i] * 50, {"k": i, "v": [i]}, "x" * (i % 60), (i, str(i))
print([check(t) for t in keep])

cache = {}
seed = 12345
for i in range(60000):
    seed = (seed * 1103515245 + 12345) % 2147483648
    k = seed % 700
    if k in cache and seed % 3 == 0:
        del cache[k]
    else:
        cache[k] = (k, "v%d" % k, [k, k + 1], lambda k=k: k * 2)
print(len(cache), all(v[0] == k and v[1] == f"v{k}" and v[2][1] == k + 1 and v[3]() == 2 * k for k, v in cache.items()))


def counter():
    n = 0
    hist = []
    def inc(by=1):
        nonlocal n
        n += by
        hist.append(str(n))
        if len(hist) > 5: del hist[:3]
        return n
    def show(): return n, hist
    return inc, show


pairs = [counter() for _ in range(300)]
for r in range(60):
    for i, (inc, _) in enumerate(pairs): inc(i % 5)
print([show() for _, show in pairs[:7]], sum(show()[0] for _, show in pairs))

gens = [(x * i for x in range(1000)) for i in range(200)]
total = 0
for step in range(30):
    for g in gens: total += next(g)
    junk = ["%d-%d" % (step, j) for j in range(500)]
del gens
print(total, junk[-1])

text, parts = "", []
for i in range(3000):
    text += chr(97 + i % 26)
    if len(text) > 200: parts.append(text); text = text[150:]
print(len(parts), hash("".join(parts)) == hash("".join(parts)), "".join(parts)[-30:], sum(map(len, parts)))

ring = []
for i in range(2000):
    a = {}; b = [a]; a["b"] = b; a["me"] = a
    ring.append(b)
    if len(ring) > 50: ring.pop(0)
print(all(r[0]["b"] is r and r[0]["me"] is r[0] for r in ring), len(ring))

live = [list(range(i % 40)) for i in range(4000)]
for i in range(0, 4000, 3): live[i] = None
more = [[i] * 20 for i in range(4000)]
print(sum(len(x) for x in live if x is not None), all(x is None or x == list(range(i % 40)) for i, x in enumerate(live)), more[-1][0])


class Dying:
    alive = 0
    def __init__(self, s): self.s = s; self.big = [s] * 30
    def __eq__(self, o): junk = [str(i) for i in range(20)]; return self.s == o.s
    def __hash__(self): junk = {i: str(i) for i in range(10)}; return hash(self.s)
    def __lt__(self, o): junk = "".join(str(i) for i in range(10)); return self.s < o.s


s = {Dying("k%d" % (i % 90)) for i in range(2000)}
print(len(s), [x.s for x in sorted(s)][:4], all(x.big[29] == x.s for x in s), Dying("k5") in s, Dying("zz") in s)
