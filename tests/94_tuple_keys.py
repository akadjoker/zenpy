# A tuple (a list in Zen) used as a dict key or set member hashes and compares
# by value, as in Python: a new equal tuple finds the entry. Before, only the
# same list object did.
c = {}
c[(1, 2)] = 'a'
c[(3, 4)] = 'b'
k = (1, 1 + 1)
assert k in c and c[k] == 'a' and c.get(k) == 'a'
assert (1, 3) not in c and c.get((1, 3), 'x') == 'x'
assert c.pop(k, None) == 'a' and c.pop(k, None) is None
assert [list(t) for t in c] == [[3, 4]]

d = {(0, 0): 1}
d.pop((0, 0), None)
assert len(d) == 0

c2 = {}
c2[(5, 6)] = 1
c2[(5, 6)] = 2
assert len(c2) == 1 and c2[(5, 6)] == 2

# del, setdefault, update, insertion order kept
g = {}
for y in range(3):
    for x in range(3):
        g[(x, y)] = x * 10 + y
del g[(1, 1)]
assert (1, 1) not in g and len(g) == 8
assert g.setdefault((0, 0), 99) == 0 and g.setdefault((1, 1), 77) == 77 and len(g) == 9
g.update({(2, 2): -1, (5, 5): 55})
assert g[(2, 2)] == -1 and g[(5, 5)] == 55 and len(g) == 10
assert [list(t) for t in g][:3] == [[0, 0], [1, 0], [2, 0]]
assert [list(t) for t in g][-2:] == [[1, 1], [5, 5]]
items = list(g.items())
assert list(items[0][0]) == [0, 0] and items[0][1] == 0

# neighbours, the common grid idiom
cells = {(0, 0): 'a', (1, 0): 'b'}
x, y = 0, 0
assert (x + 1, y) in cells and (x, y + 1) not in cells
assert cells.pop((x, y + 1), None) is None and cells.pop((x + 1, y), None) == 'b'

# nested tuples and mixed element types
n = {((1, 2), 3): 'n', ('a', (1.5, None)): 'm'}
assert n[((1, 2), 3)] == 'n' and n[('a', (1.5, None))] == 'm'
assert ((1, 2), 4) not in n and ((1, 2, 0), 3) not in n
# 1 == 1.0 == True: the same key, inside a tuple too
f = {(1, 2): 'i'}
assert f[(1.0, 2.0)] == 'i' and (True, 2) in f
f[(1.0, 2)] = 'f'
assert len(f) == 1 and f[(1, 2)] == 'f'
assert {1: 'a'}[1.0] == 'a' and {1.0: 'b'}[True] == 'b'
# empty tuple
e = {(): 0}
assert () in e and (0,) not in e

# dict comprehension, dict(zip(...))
dc = {(i, i * i): i for i in range(5)}
assert dc[(3, 9)] == 3 and (4, 16) in dc and len(dc) == 5
dz = dict(zip([(0, 1), (2, 3)], 'xy'))
assert dz[(2, 3)] == 'y'

# sets
s = set([(1, 2), (1, 2)])
assert len(s) == 1 and (1, 2) in s
s.add((1, 1 + 1))
assert len(s) == 1
s.add((3, 4))
s.discard((1, 2))
assert (1, 2) not in s and len(s) == 1
s.remove((3, 4))
assert len(s) == 0
a = {(0, 0), (0, 1), (1, 1)}
b = {(1, 1), (2, 2)}
assert len(a | b) == 4 and a & b == {(1, 1)} and len(a - b) == 2 and len(a ^ b) == 3
assert {(1, 1)} <= a and not a.isdisjoint(b)
assert {(i % 2, 0) for i in range(6)} == {(0, 0), (1, 0)}
assert {(1, 2): 1} == {(1, 2): 1}

# a list that is not used as a key stays a list: == by value, identity unchanged
l1 = [1, 2]
l2 = [1, 2]
assert l1 == l2 and l1 is not l2
# dicts and sets as keys keep identity (Python would reject them)
m1 = {}
m2 = {}
km = {}
km[m1] = 1
assert m1 in km and m2 not in km
print("ok")
