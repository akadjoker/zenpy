# generators, next, list(gen), tuples
def count(n):
    i = 0
    while i < n:
        yield i
        i += 1
g = count(3)
print(next(g), next(g), next(g))
try:
    next(g)
except StopIteration:
    print("stop")
print(next(g, "default"), list(g))
print(list(count(4)), sum(count(5)), max(count(5)), min(count(5), default=0))
print(sorted(count(3), reverse=True), list(enumerate(count(2))) == [(0, 0), (1, 1)])
g = count(5)
print(next(g)); print(list(g)); print(list(g))
for v in count(3): print(v)
a, b, c = count(3); print(a + b + c)
first, *rest = count(4); print(first, rest)
print(3 in count(5), 9 in count(5))
print([x * 2 for x in count(4) if x % 2 == 0])
def inf():
    n = 0
    while True:
        yield n
        n += 1
g = inf()
for v in g:
    if v > 3: break
print(v, next(g))
def two():
    yield 1
    yield 2
    return 3
print(list(two()))
g = two(); next(g); next(g)
try:
    next(g)
except StopIteration as e:
    print(e.value)
def chain(*its):
    for it in its:
        for v in it:
            yield v
print(list(chain([1], "ab", count(2))))
def fib():
    a, b = 0, 1
    while True:
        yield a
        a, b = b, a + b
f = fib()
print([next(f) for _ in range(10)])
def sq(src):
    for v in src: yield v * v
def evens(src):
    for v in src:
        if v % 2 == 0: yield v
print(list(evens(sq(count(8)))))
def with_try():
    try:
        yield 1
        yield 2
    finally:
        print("closed")
print(list(with_try()))
def raiser():
    yield 1
    raise ValueError("in gen")
try:
    for v in raiser(): print(v)
except ValueError as e:
    print(e)
class Tree:
    def __init__(self, v, kids=()): self.v = v; self.kids = kids
    def walk(self):
        yield self.v
        for k in self.kids:
            for x in k.walk():
                yield x
print(list(Tree(1, [Tree(2, [Tree(3)]), Tree(4)]).walk()))
def closure_gen(k):
    def inner():
        for i in range(k): yield i + k
    return inner()
print(list(closure_gen(3)))
def locals_gen():
    acc = []
    for i in range(3):
        x = i * 10
        acc.append(x)
        yield list(acc)
print(list(locals_gen()))
a = count(3); b = count(3)
print(next(a), next(b), next(a))
print(list(zip(count(3), count(5)))[2][1], len(list(zip(count(3), count(5)))))
print(list(map(lambda v: v + 1, count(3))), list(filter(None, count(3))))
print(any(v > 2 for v in count(5)), all(v < 5 for v in count(5)))
print(sum(v * v for v in range(4)), max((v for v in range(4)), default=9))
print(",".join(str(v) for v in count(3)))
it = iter([1, 2, 3])
print(next(it), list(it))
it = iter("ab"); print(next(it), next(it), next(it, None))
t = (1, 2, 3)
print(t[0], t[-1], len(t), sum(t), t.count(2), t.index(3), 2 in t)
x, y = 1, 2
x, y = y, x
print(x, y)
(p, (q, r)) = (1, (2, 3)); print(p + q * r)
for i, (n, m) in enumerate([("a", 1), ("b", 2)]): print(i, n, m)
def ret(): return 1, 2
u, v = ret(); print(u, v, ret()[1], len(ret()))
print((1, 2) == (1, 2), (1, 2) < (1, 3), max([(1, "a"), (2, "b")])[1])
d = {}
d[(0, 0)] = 1
d[(0, 0)] += 1
print(d[(0, 0)])
print(sorted([(2, "b"), (1, "z"), (1, "a")])[0][1])
try:
    t[0] = 9
    print("mutated")
except TypeError:
    print("TypeError")
def yret():
    got = yield 1
    print("got", got)
    yield 2
g = yret()
print(next(g))
print(next(g))
def early(n):
    if n == 0: return
    yield n
print(list(early(0)), list(early(1)))
