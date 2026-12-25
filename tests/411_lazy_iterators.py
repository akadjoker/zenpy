# J66: zip, enumerate, map, filter and reversed give an iterator: one item at a time, one pass, over the live list
# (what python3 gives is at the end).
out = []


def show(*what):
    out.append(" ".join([str(w) for w in what]))


# 1 interleaving
log = []
def f(x):
    log.append(("f", x)); return x
def g(n):
    for i in range(n):
        log.append(("g", i)); yield i
for x in map(f, [1, 2]): log.append(("body", x))
for x in filter(lambda v: v % 2, g(9)):
    log.append(("body", x)); break
show(log); log.clear()
show(any(map(f, [0, 1, 2])), next(map(f, g(3))), log)
# 2 live sources
s = [5, 4, 1]; r = []
for i, (a, b) in enumerate(zip(s, s[1:] + [1])):
    r.append((a, b))
    if i < 2: s[i + 1] = 4
show(r)
xs = [1, 2, 3]; r = []
for x in reversed(xs):
    r.append(x); xs[0] = 9
show(r)
xs = [1, 2, 3, 4]; r = []
for x in reversed(xs):
    r.append(x); xs.pop()
show(r)
e = enumerate(xs); z = zip(xs, "ab"); xs.append(7); show(list(e), list(z))
# 3 one pass
z = zip([1, 2], "ab"); show(list(z), list(z), next(z, None), iter(z) is z, bool(z))
z = zip([1, 2, 3], [1, 2, 3]); show(next(z), list(z))
it = iter(range(6)); show(list(zip(it, it)), list(zip(*[iter(range(6))] * 3)))
# 4 what is not there
for text in ("len(map(f, []))", "zip([1])[0]", "reversed([1]) + [2]", "enumerate([1])[0]"):
    try: show(eval(text))
    except TypeError as err: show("TypeError")
show(map(f, []) == [], [type(k).__name__ for k in (map(f, []), filter(f, []), zip(), enumerate([]))])
# 5 errors come at the call, or at the item
for call in (lambda: map(f, 3), lambda: zip([], 3), lambda: enumerate(3), lambda: filter(f, 3), lambda: reversed({1}), lambda: enumerate([], "a")):
    try: call(); show("no error")
    except TypeError as err: show("TypeError")
m = map(int, ["1", "x", "3"]); r = []
while True:
    try: r.append(next(m))
    except ValueError: r.append("bad")
    except StopIteration: break
show(r)
def stop(x):
    if x == 2: raise StopIteration
    return x
show(list(map(stop, [1, 2, 3])))
z = zip([1, 2], [1], strict=True); show(next(z))
try: next(z)
except ValueError as err: show(err)
d = {1: 1, 2: 2}; z = zip(d, d); next(z); d[3] = 3
try: list(z)
except RuntimeError as err: show(err)
# 6 sources
rows = [[i, i + 1] for i in range(300)]; show([len(c) for c in zip(*rows)])
show(list(zip()), list(map(lambda *a: sum(a), [1, 2], (3, 4), range(9))), list(enumerate("ab", 5)), list(filter(None, [0, 1, "", "a"])))
show(list(reversed("abc")), list(reversed(range(1, 10, 3))), list(reversed({1: 0, 2: 0})), list(reversed((1, 2))))
a, b = map(int, "3 4".split()); show(a, b, max(map(len, ["a", "bcd"])), "-".join(map(str, [1, 2])), 4 in map(int, "345"))
show(dict(zip("ab", [1, 2])), sorted(zip([2, 1], "ab")), [*map(str, [1])], {**dict(zip("a", [1]))})
# 7 endless
from itertools import count, islice
show(list(islice(map(lambda x: x * x, count()), 4)), next(filter(lambda x: x > 5, count())), next(enumerate(count())))
# 8 many steps, garbage in between
t = 0
for i, s in enumerate(map(str, filter(lambda x: x % 3, map(lambda p: p[0] + p[1], zip(range(50000), range(50000)))))):
    t += i + len([s] * 5)
show(t)
# 9 filters inside filters
def primes():
    it = iter(range(2, 10 ** 6))
    while True:
        p = next(it); yield p
        it = filter(lambda x, p=p: x % p, it)
show(list(islice(primes(), 200))[-1])
# 10 methods, and what a script cannot reach
z = zip("ab", [1, 2])
show(z.__next__(), z.__iter__() is z, hasattr(z, "__next__"))
try: vars(z)
except TypeError as err: show(err)
try: reversed(zip([1], [2]))
except TypeError as err: show(err)
class Seq:
    def __len__(self): return 3
    def __getitem__(self, i): show("get", i); return i * 10
for v in reversed(Seq()): show(v)
class Own:
    def __reversed__(self): return iter([9, 8])
show(list(reversed(Own())), list(reversed([])), list(reversed(range(0))), list(reversed(range(10, 0, -3))))
show(list(reversed(range(-2**63, -2**63 + 3))), next(reversed(range(2**62))))
# 11 the same iterator stepped from inside its own function
it = iter([1, 2, 3, 4, 5, 6])
m = map(lambda x: (x, next(it, None)), it); show(list(m))
inner = map(lambda x: x if x > 2 else next(inner), [1, 2, 3, 4]); show(list(inner))
def last(x):
    return [x, list(m2)]
m2 = map(last, [1, 2, 3]); show(list(m2))
def greedy(x):
    list(own)
    return True
own = filter(greedy, [["a" + str(k)] for k in range(3)]); show(list(own))
own = filter(greedy, iter([["b" + str(k)] for k in range(3)])); show(next(own), next(own, None))
def pick(x):
    return x[0] + str(next(own, None))
own = map(pick, [["c"], ["d"], ["e"]]); show(list(own))
def fail(x):
    x += "b"
    return x
def texts():
    for i in range(3):
        s = "a"; s += str(i); yield s
show(list(filter(fail, texts())), list(zip(texts(), texts())))
# 12 pow is ** (past 64 bits, where Python has long integers, at the end)
show(pow(9, 19), pow(-2, 63), pow(1, 10**9), pow(2, -1), pow(2.0, 100), pow(True, 5))

want = """\
[('f', 1), ('body', 1), ('f', 2), ('body', 2), ('g', 0), ('g', 1), ('body', 1)]
True 0 [('f', 0), ('f', 1), ('g', 0), ('f', 0)]
[(5, 4), (4, 1), (4, 1)]
[3, 2, 9]
[4, 3, 2, 1]
[(0, 7)] [(7, 'a')]
[(1, 'a'), (2, 'b')] [] None True True
(1, 1) [(2, 2), (3, 3)]
[(0, 1), (2, 3), (4, 5)] [(0, 1, 2), (3, 4, 5)]
TypeError
TypeError
TypeError
TypeError
False ['map', 'filter', 'zip', 'enumerate']
TypeError
TypeError
TypeError
TypeError
TypeError
TypeError
[1, 'bad', 3]
[1]
(1, 1)
zip() argument 2 is shorter than argument 1
dictionary changed size during iteration
[300, 300]
[] [4, 7] [(5, 'a'), (6, 'b')] [1, 'a']
['c', 'b', 'a'] [7, 4, 1] [2, 1] [2, 1]
3 4 3 1-2 True
{'a': 1, 'b': 2} [(1, 'b'), (2, 'a')] ['1'] {'a': 1}
[0, 1, 4, 9] 6 (0, 0)
555694443
1223
('a', 1) True True
vars() argument must have __dict__ attribute
'zip' object is not reversible
get 2
20
get 1
10
get 0
0
[9, 8] [] [] [1, 4, 7, 10]
[-9223372036854775806, -9223372036854775807, -9223372036854775808] 4611686018427387903
[(1, 2), (3, 4), (5, 6)]
[3, 4]
[[1, [[2, [[3, []]]]]]]
[['a0']]
['b0'] None
['cdeNone']
['a0', 'a1', 'a2'] [('a0', 'a0'), ('a1', 'a1'), ('a2', 'a2')]
1350851717672992089 -9223372036854775808 1 0.5 1.2676506002282294e+30 1
""".splitlines()
assert len(out) == len(want), len(out)
for k in range(len(want)):
    assert out[k] == want[k], (k, out[k], want[k])
for call in (lambda: pow(9, 20), lambda: pow(-3, 41)):
    try:
        call()
        assert False
    except OverflowError as err:
        assert "does not fit in a 64-bit integer" in str(err)
print("ok")
