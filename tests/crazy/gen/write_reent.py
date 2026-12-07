"""Writes cases of tests/crazy (see tests/crazy/gen/gen_cases.py, which runs it).
    python3 THIS.py DIR [small|big]   small: under 200 KB (kept in git), big: the rest (tests/crazy/generated)"""
import os, sys
D = sys.argv[1]
SIZE = sys.argv[2] if len(sys.argv) > 2 else ""
C = {}
C["reent_sort_key_mutates"] = '''# expect: out|ValueError|RuntimeError
xs = [5, 3, 1, 4, 2]
def k(x):
    xs.append(x)
    return x
try:
    xs.sort(key=k)
    print(len(xs) >= 5)
except ValueError:
    print("ValueError")
'''
C["reent_sort_key_clears"] = '''# expect: out|ValueError|RuntimeError
xs = list(range(50))
def k(x):
    xs.clear()
    return -x
try:
    xs.sort(key=k)
except ValueError:
    print("ValueError")
print(len(xs) in (0, 50))
'''
C["reent_sorted_key_mutates_source"] = '''xs = list(range(20))
def k(x):
    xs.append(x)
    del xs[0]
    return -x
r = sorted(xs, key=k)
print(r[:3], len(r))
'''
C["reent_lt_mutates_list"] = '''# expect: out|ValueError|RuntimeError
class A:
    def __init__(self, v):
        self.v = v
    def __lt__(self, o):
        xs.append(A(0))
        xs.pop(0)
        return self.v < o.v
xs = [A(i) for i in (5, 3, 8, 1, 9, 2)]
try:
    xs.sort()
    print(len(xs))
except ValueError:
    print("ValueError")
'''
C["reent_lt_raises_mid_sort"] = '''class A:
    def __init__(self, v):
        self.v = v
    def __lt__(self, o):
        if self.v == 7 or o.v == 7:
            raise KeyError("seven")
        return self.v < o.v
xs = [A(i) for i in range(10, 0, -1)]
try:
    xs.sort()
except KeyError:
    print("KeyError")
print(sorted(a.v for a in xs))
'''
C["reent_eq_mutates_during_in"] = '''class A:
    def __eq__(self, o):
        xs.clear()
        return False
xs = [A(), A(), A(), 1, 2]
print(5 in xs, len(xs))
'''
C["reent_eq_mutates_during_index"] = '''# expect: out|ValueError
class A:
    def __eq__(self, o):
        xs.append(A())
        return len(xs) > 50
xs = [A()]
print(xs.index(7), len(xs))
'''
C["reent_eq_mutates_during_remove"] = '''class A:
    def __eq__(self, o):
        del xs[:]
        return False
xs = [A(), A(), 3]
try:
    xs.remove(3)
except ValueError:
    print("ValueError")
print(len(xs))
'''
C["reent_eq_mutates_during_count"] = '''class A:
    def __eq__(self, o):
        xs.pop()
        return True
xs = [A(), A(), A(), A()]
print(xs.count(1), len(xs))
'''
C["reent_hash_mutates_dict"] = '''# expect: out|RuntimeError
class K:
    def __init__(self, v):
        self.v = v
    def __hash__(self):
        d[len(d) + 100] = 1
        return hash(self.v)
    def __eq__(self, o):
        return isinstance(o, K) and o.v == self.v
d = {}
try:
    for i in range(20):
        d[K(i)] = i
except RuntimeError:
    print("RuntimeError")
print(len(d) >= 20)
'''
C["reent_eq_mutates_dict_lookup"] = '''# expect: out|RuntimeError
class K:
    def __init__(self, v):
        self.v = v
    def __hash__(self):
        return 1
    def __eq__(self, o):
        d.clear()
        return False
d = {}
for i in range(8):
    d[i * 1000] = i
d[K(0)] = 5
try:
    print(K(1) in d, len(d))
except RuntimeError:
    print("RuntimeError")
'''
C["reent_eq_mutates_set"] = '''# expect: out|RuntimeError
class K:
    def __init__(self, v):
        self.v = v
    def __hash__(self):
        return 7
    def __eq__(self, o):
        for i in range(100):
            s.add(i * 31 + 1000)
        return False
s = {K(0)}
try:
    s.add(K(1))
    print(len(s) > 2)
except RuntimeError:
    print("RuntimeError")
'''
C["reent_dict_iter_mutate"] = '''d = {i: i for i in range(10)}
try:
    for k in d:
        d[k + 100] = 1
except RuntimeError:
    print("RuntimeError")
d2 = {i: i for i in range(10)}
try:
    for k in d2:
        del d2[k]
except RuntimeError:
    print("RuntimeError2")
d3 = {1: 1, 2: 2}
for k in list(d3):
    del d3[k]
print(d3)
'''
C["reent_list_iter_mutate"] = '''xs = [1, 2, 3]
n = 0
for x in xs:
    if n < 10:
        xs.append(x)
    n += 1
print(n, len(xs))
ys = list(range(10))
for y in ys:
    ys.remove(y)
print(ys)
zs = [1, 2, 3]
for z in zs:
    zs.clear()
print(zs)
'''
C["reent_set_iter_mutate"] = '''# expect: out|RuntimeError
s = set(range(5))
try:
    for x in s:
        s.add(x + 100)
    print(len(s) > 5)
except RuntimeError:
    print("RuntimeError")
'''
C["reent_map_callback_mutates"] = '''xs = [1, 2, 3]
def f(x):
    xs.append(x)
    return x * 2
print(list(map(f, xs))[:3])
ys = [1, 2, 3, 4]
print(list(filter(lambda y: ys.pop() > 0 if ys else False, ys)))
'''
C["reent_repr_mutates"] = '''class A:
    def __repr__(self):
        xs.clear()
        return "A"
xs = [A(), A(), 3]
print(repr(xs) in ("[A, A, 3]", "[A]"), len(xs))
d = {}
class B:
    def __repr__(self):
        d.clear()
        return "B"
d[1] = B()
d[2] = B()
print(str(d)[:3] if d is not None else "")
'''
C["reent_str_mutates_during_join"] = '''class A:
    def __str__(self):
        xs.clear()
        return "a"
xs = [A(), A()]
try:
    print("-".join([str(x) for x in xs]))
except Exception as e:
    print(type(e).__name__)
'''
C["reent_max_key_mutates"] = '''xs = [3, 1, 2]
def k(x):
    xs.clear()
    return x
print(max(xs, key=k), min([5, 4], key=lambda v: -v))
'''
C["reent_dict_update_self"] = '''d = {1: 1}
d.update(d)
print(d)
xs = [1, 2]
xs.extend(xs)
print(xs)
xs += xs
print(xs)
s = {1, 2}
s.update(s)
print(s)
'''
C["reent_list_sort_in_key"] = '''# expect: out|ValueError|RuntimeError
xs = [3, 1, 2]
def k(x):
    xs.sort()
    return x
try:
    xs.sort(key=k)
    print(xs)
except ValueError:
    print("ValueError")
'''
C["reent_gc_in_eq"] = '''# stress-every: 1
class A:
    def __init__(self, v):
        self.v = v
    def __eq__(self, o):
        junk = [[i] * 10 for i in range(50)]
        return isinstance(o, A) and self.v == o.v
    def __hash__(self):
        junk = {i: str(i) for i in range(20)}
        return self.v
d = {}
for i in range(60):
    d[A(i)] = [i] * 3
print(sum(len(d[A(i)]) for i in range(60)))
print(sorted([A(3), A(1), A(2)], key=lambda a: [a.v] * 5)[0].v)
'''
for k, v in C.items():
    if (SIZE == "small" and len(v) >= 200000) or (SIZE == "big" and len(v) < 200000):
        continue
    with open(os.path.join(D, k + ".py"), "w", encoding="utf-8") as f:
        f.write(v)
print(len(C))
