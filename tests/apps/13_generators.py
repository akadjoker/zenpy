# Generator-heavy workload: recursive generators (tree walks, permutations),
# infinite pipelines stopped early, interleaving several live generators,
# generators closing over mutable state, generator expressions in builtins.
def naturals(start=0):
    n = start
    while True:
        yield n
        n += 1

def take(n, it):
    out = []
    for x in it:
        if len(out) >= n:
            break
        out.append(x)
    return out

def gfilter(pred, it):
    for x in it:
        if pred(x):
            yield x

def gmap(fn, it):
    for x in it:
        yield fn(x)

def primes():
    found = []
    for n in naturals(2):
        ok = True
        for p in found:
            if p * p > n:
                break
            if n % p == 0:
                ok = False
                break
        if ok:
            found.append(n)
            yield n

print(take(15, primes()))
print(take(8, gmap(lambda x: x * x, gfilter(lambda x: x % 3 == 1, naturals()))))

class Tree:
    def __init__(self, v, kids):
        self.v = v
        self.kids = kids

def build(depth, v):
    if depth == 0:
        return Tree(v, [])
    return Tree(v, [build(depth - 1, v * 3 + i) for i in range(3)])

def preorder(t):
    yield t.v
    for k in t.kids:
        for v in preorder(k):
            yield v

def leaves_with_depth(t, d):
    if not t.kids:
        yield [t.v, d]
    for k in t.kids:
        for x in leaves_with_depth(k, d + 1):
            yield x

t = build(5, 1)
pre = list(preorder(t))
print(len(pre), pre[:12], sum(pre))
lw = list(leaves_with_depth(t, 0))
print(len(lw), lw[:3], lw[-1])

def perms(xs):
    if len(xs) <= 1:
        yield list(xs)
        return
    for i in range(len(xs)):
        for p in perms(xs[:i] + xs[i + 1:]):
            yield [xs[i]] + p

ps = perms([1, 2, 3, 4, 5, 6])
first = take(3, ps)
rest = sum(1 for _ in ps)
print(first, rest)

def round_robin(*gens):
    live = list(gens)
    while live:
        nxt = []
        for g in live:
            got = False
            for x in g:
                yield x
                got = True
                break
            if got:
                nxt.append(g)
        live = nxt

def countdown(tag, n):
    while n > 0:
        yield tag + str(n)
        n -= 1

print(list(round_robin(countdown("a", 3), countdown("b", 5), countdown("c", 1))))

def accumulate(it):
    total = 0
    for x in it:
        total += x
        yield total

acc = list(accumulate(gmap(lambda x: x % 7, take(50, naturals(10)))))
print(acc[:10], acc[-1])

def chunks(it, k):
    buf = []
    for x in it:
        buf.append(x)
        if len(buf) == k:
            yield buf
            buf = []
    if buf:
        yield buf

print([sum(c) for c in chunks(range(23), 5)], max(len(c) for c in chunks("abcdefghij", 4)))
print(sum(x * x for x in range(1000) if x % 7 == 3), any(x > 990 for x in range(1000)), all(x < 5 for x in range(5)))
print([list(t) for t in sorted((x % 5, -x) for x in range(12))[:4]] == sorted([[x % 5, -x] for x in range(12)])[:4])

gens = [naturals(i * 100) for i in range(50)]
heads = []
for r in range(3):
    for g in gens:
        for x in g:
            heads.append(x)
            break
print(len(heads), heads[:3], heads[-3:], sum(heads))

def fib_gen():
    a = 0
    b = 1
    while True:
        yield a
        a, b = b, a + b
fg = fib_gen()
print(take(20, fg), take(3, fg))
