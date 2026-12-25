# Script code that runs in the middle of a native and changes what the native is working on. No crash, and where Python defines the answer, that answer.
def tryit(f):
    try: return f()
    except (ValueError, RuntimeError, IndexError, KeyError, TypeError) as e: return type(e).__name__
L = [5, 3, 8, 1]
def key(x):
    L.clear(); return x
print(tryit(lambda: L.sort(key=key)))
L = list(range(10))
print([L.pop() for x in L], L); L = list(range(6)); r = []
for x in L:
    r.append(x)
    if x < 4: L.insert(0, x + 10) if x % 2 else L.append(x * 3)
    if len(L) > 20: break
print(r, L)
L = [1, 2, 3, 4]; print(list(map(lambda x: L.append(x) or len(L) if len(L) < 9 else x, L)), L)
L = [3, 1, 2]
def rep(x): L[:] = []; return str(x)
print(",".join(map(rep, L)), L)
class Evil:
    def __init__(self, n, c=None): self.n, self.c = n, c
    def __eq__(self, o):
        if self.c is not None: self.c.clear()
        return self.n == getattr(o, "n", o)
    def __hash__(self): return 1
    def __str__(self):
        if self.c is not None: self.c.clear()
        return "E%d" % self.n
    __repr__ = __str__
    def __lt__(self, o):
        if self.c: self.c.pop()
        return self.n < o.n
    def __bool__(self): self.c.append(self.c.pop(0)); return self.n > 0
    def __index__(self): self.c.clear(); return 1
    def __iter__(self): self.c.clear(); return iter([1, 2])
    def __len__(self): self.c.clear(); return 2
    def __del__(self): pass
L = []; L += [Evil(1, L), Evil(2), Evil(3)]; print(2 in L, L)
L = []; L += [Evil(1), Evil(2, L), Evil(3)]; print(tryit(lambda: L.index(9)), len(L))
L = []; L += [Evil(1), Evil(2, L), Evil(3)]; print(tryit(lambda: L.remove(7)), len(L))
L = []; L += [Evil(1), Evil(2, L), Evil(3)]; print(L.count(3), len(L))
L = []; L += [Evil(1), Evil(2, L), Evil(3)]; M = [Evil(1), Evil(2), Evil(4)]; print(L == M, len(L))
L = []; L += [Evil(1, L), Evil(2), Evil(3)]; print("".join(str(x) for x in L), L)
L = []; L += [Evil(1, L), Evil(2)]; print(len(repr(L)) > 0, len(L))
L = []; L += [Evil(i % 5, L) for i in range(12)]; print(len(sorted(L)) , 1)
L = []; L += [Evil(1, L), Evil(2, L), Evil(3, L)]; print(all(L), len(L))
L = [1, 2, 3]; print(tryit(lambda: L[Evil(0, L)]), L); L = [1, 2, 3]
def setit(): L[Evil(0, L)] = 5
print(tryit(setit), L); L = [1, 2, 3]
def slc(): L[0:2] = Evil(0, L); return L
print(slc()); L = [1, 2]; L.extend(Evil(0, L)); print(L)
D = {i: i for i in range(8)}
def grow():
    for k in D: D[k + 100] = 1
print(tryit(grow)); S = set(range(8))
def shrink():
    for k in S: S.discard(k)
print(tryit(shrink), len(S))
D = {"a": 1, "b": 2}
class K:
    def __hash__(self): D.clear(); return hash("a")
    def __eq__(self, o): return True
D[K()] = 3; print(len(D))
def g():
    for i in range(5): X.append(i); yield i
X = [9]; X[0:1] = g(); print(X); print(tuple(g()), max(g(), key=lambda v: X.clear() or v), X)
out = []
def rec(n): return sorted(range(n), key=lambda x: sum(map(lambda y: y, rec(n - 1))) * -x) if n else [0]
print(rec(6)); print(list(map(lambda x: list(map(lambda y: list(filter(lambda z: z != y, range(x))), range(x))), range(4)))[-1])
def dn(n): return max([n], key=lambda _: dn(n + 1))
print(tryit(lambda: dn(0)) if False else "skip")
class R:
    def __init__(self, d): self.d = d
    def __repr__(self): return "R" + repr(self.d - 1 and R(self.d - 1))
    def __eq__(self, o): return [R(self.d - 1)] == [R(o.d - 1)] if self.d else True
    def __hash__(self): return self.d
print(repr(R(20)), R(30) == R(30))
try: repr(R(100000)); print("no")
except RecursionError: print("RecursionError")
try: R(100000) == R(100000); print("no")
except RecursionError: print("RecursionError")
try:
    f = lambda n: sorted([n, n], key=f and (lambda v: f(v + 1))); f(0)
except RecursionError: print("RecursionError")
self_l = []; self_l.append(self_l); self_l.append({"me": self_l}); print(self_l, len(str(self_l)))
