# Tuples (arrays) as dict/set keys compare by content; other objects hash by
# identity instead of all sharing hash 0 (one bucket, O(n) per insert).
d = {}
d[(7, 3)] = 0.0
d[(3, 5)] = 0.0
assert d[(7, 3)] == 0.0 and (7, 3) in d and (3, 4) not in d
x = 7
assert d.get((x, 3)) == 0.0 and d.get((x, 4), "no") == "no"
for k in d:
    d[k] = 1.0
assert d[(7, 3)] == 1.0 and len(d) == 2
t = (7, 3)
d[t] = 5
assert len(d) == 2 and d[(7, 3)] == 5
del d[(3, 5)]
assert len(d) == 1 and (3, 5) not in d
s = set()
for i in range(50):
    s.add((i % 10, i % 5))
assert len(s) == 10 and (3, 3) in s and (3, 4) not in s
g = {((1, 2), "a"): 1, (1.0, 2): 2}
assert g[((1, 2), "a")] == 1 and g[(1, 2)] == 2   # (1.0, 2) == (1, 2)
grid = {}
for yy in range(30):
    for xx in range(30):
        grid[(xx, yy)] = xx * yy
assert len(grid) == 900 and grid[(29, 29)] == 841 and sum(grid[(i, i)] for i in range(30)) == 8555
# instances: identity keys, many of them
class A:
    pass
objs = [A() for _ in range(20000)]
seen = set(objs)
assert len(seen) == 20000 and objs[123] in seen and A() not in seen
m = {o: i for i, o in enumerate(objs)}
assert m[objs[19999]] == 19999
lst = [[1, 2], [3, 4]]
assert [3, 4] in lst and (5, 6) not in lst
print("ok")
