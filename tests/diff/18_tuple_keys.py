c = {}
c[(1, 2)] = 'a'
c[(3, 4)] = 'b'
k = (1, 1 + 1)
print(k in c, c[k], c.get(k), (1, 3) in c, c.get((1, 3), 'x'))
print(c.pop(k, None), c.pop(k, None), [list(t) for t in c])
d = {(0, 0): 1}
d.pop((0, 0), None)
print(d, len(d))
c2 = {}
c2[(5, 6)] = 1
c2[(5, 6)] = 2
print(len(c2), c2[(5, 6)])
g = {}
for y in range(3):
    for x in range(3):
        g[(x, y)] = x * 10 + y
del g[(1, 1)]
print((1, 1) in g, len(g), g.setdefault((0, 0), 99), g.setdefault((1, 1), 77), len(g))
g.update({(2, 2): -1, (5, 5): 55})
print(g[(2, 2)], g[(5, 5)], len(g), [list(t) for t in g], [v for t, v in g.items()])
cells = {(0, 0): 'a', (1, 0): 'b'}
x, y = 0, 0
print((x + 1, y) in cells, (x, y + 1) in cells, cells.pop((x, y + 1), None), cells.pop((x + 1, y), None), len(cells))
n = {((1, 2), 3): 'n', ('a', (1.5, None)): 'm'}
print(n[((1, 2), 3)], n[('a', (1.5, None))], ((1, 2), 4) in n, ((1, 2, 0), 3) in n)
f = {(1, 2): 'i'}
print(f[(1.0, 2.0)], (True, 2) in f)
f[(1.0, 2)] = 'f'
print(len(f), f[(1, 2)], {1: 'a'}[1.0], {1.0: 'b'}[True], () in {(): 0}, (0,) in {(): 0})
dc = {(i, i * i): i for i in range(5)}
print(dc[(3, 9)], (4, 16) in dc, len(dc), dict(zip([(0, 1), (2, 3)], 'xy'))[(2, 3)])
s = set([(1, 2), (1, 2)])
print(len(s), (1, 2) in s)
s.add((1, 1 + 1))
s.add((3, 4))
s.discard((1, 2))
print(len(s), (1, 2) in s, (3, 4) in s)
s.remove((3, 4))
print(len(s))
a = {(0, 0), (0, 1), (1, 1)}
b = {(1, 1), (2, 2)}
print(len(a | b), a & b == {(1, 1)}, len(a - b), len(a ^ b), {(1, 1)} <= a, a.isdisjoint(b))
print({(i % 2, 0) for i in range(6)} == {(0, 0), (1, 0)}, {(1, 2): 1} == {(1, 2): 1}, {(1, 2): 1} == {(1, 3): 1})
