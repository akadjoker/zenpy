# J59: the hard cases of the page bitmaps. Same output as python3 (with `from gc import collect` in front).
import os
def interned(rounds):
    # keys die and the same names are made again: they must have left the intern table, and be found once
    ok = 0
    for r in range(rounds):
        d = {}
        for i in range(300):
            d["name_" + str(i)] = i
        for i in range(300):
            if d["name_" + str(i)] == i:
                ok += 1
        d = None
        collect()
    return ok

class Leaf:
    def __init__(self, v):
        self.v = v

def files(n):
    # native objects with a destructor, dropped open: what was written must be there after a collection
    good = 0
    for r in range(n):
        for i in range(10):
            f = open("_hard_" + str(i) + ".txt", "w")
            f.write("r" + str(r) + "i" + str(i))
            f = None
        collect()
        for i in range(10):
            g = open("_hard_" + str(i) + ".txt", "r")
            if g.read() == "r" + str(r) + "i" + str(i):
                good += 1
            g.close()
    for i in range(10):
        os.remove("_hard_" + str(i) + ".txt")
    return good

def during_iteration():
    xs = [Leaf(i) for i in range(2000)]
    d = {}
    for i in range(500):
        d["k" + str(i)] = [i, Leaf(i)]
    t = 0
    for i, x in enumerate(xs):
        if i % 100 == 0:
            collect()
        t += x.v
    for k, v in d.items():
        if v[0] % 50 == 0:
            collect()
        t += v[1].v + len(k)
    return t

def gen(n):
    for i in range(n):
        yield Leaf(i)

def closures():
    base = [1]
    fs = []
    for i in range(300):
        def add(x, k=i):
            return x + k + base[0]
        fs.append(add)
    collect()
    return sum([f(1) for f in fs])

def big():
    # objects over 640 bytes, and lists that outgrow the values kept inside the object
    keep = []
    n = 0
    for i in range(400):
        s = "x" * (600 + i)
        l = [i, i + 1]
        for j in range(i % 40):
            l.append(str(j))
        if i % 7 == 0:
            keep.append((s, l))
        if i % 50 == 0:
            collect()
    for s, l in keep:
        n += len(s) + len(l)
    return n

def dynamic_fields():
    t = 0
    for i in range(3000):
        a = Leaf(i)
        a.extra = [i]
        a.more = "m" + str(i)
        if i % 500 == 0:
            collect()
        t += a.v + a.extra[0] + len(a.more)
    return t

def shrink():
    out = []
    for size in (100000, 100, 50000, 10):
        xs = [Leaf([i]) for i in range(size)]
        survivors = xs[::997]
        xs = None
        collect()
        collect()
        ys = [Leaf(i) for i in range(5000)]
        out.append(sum([s.v[0] for s in survivors]) + sum([y.v for y in ys]))
    return out

print(interned(20))
print(files(5))
print(during_iteration())
print(sum([x.v for x in gen(5000)]))
print(closures())
print(big())
print(dynamic_fields())
print(shrink())
