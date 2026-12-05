# dicts and sets
d = {"b": 2, "a": 1}
print(len(d), d["a"], d.get("z"), d.get("z", 9), "a" in d, "z" not in d)
d["c"] = 3
print(d)
print(list(d), list(d.keys()), list(d.values()))
for k, v in d.items(): print(k, v)
del d["b"]
print(d, d.pop("a"), d)
print(d.pop("q", -1))
d.setdefault("s", []).append(1)
d.setdefault("s", []).append(2)
print(d["s"], d.get("c"))
d.update({"x": 1, "c": 30})
print(d)
d.update(y=5)
print(d["y"])
e = d.copy(); e["x"] = 100
print(d["x"], e["x"])
d.clear()
print(d, len(d), bool(d), bool(e))
sq = {i: i * i for i in range(5)}
print(sq)
print({k: v for k, v in sq.items() if v > 3})
print(max(sq, key=lambda k: sq[k]), min(sq.values()), sum(sq))
print(dict([["a", 1], ["b", 2]]), dict(a=1, b=2), dict(zip("ab", [1, 2])))
m = {"a": 1}
m2 = {"b": 2}
print({**m, **m2, "c": 3})
print(m | m2)
m |= m2
print(m)
print(m == {"b": 2, "a": 1}, m != {"a": 1})
n = {1: "int", "1": "str", 2.0: "float", True: "bool", None: "none"}
print(n[1], n["1"], n[2], n[2.0], n[None], len(n))
nest = {"a": {"b": {"c": 1}}}
nest["a"]["b"]["c"] += 4
print(nest)
tk = {}
tk[(1, 2)] = "pair"
tk[1, 3] = "pair2"
print(tk[(1, 2)], tk[(1, 3)], (1, 2) in tk, len(tk))
print(list(reversed(list({"a": 1, "b": 2}))))
for i, k in enumerate({"p": 1, "q": 2}): print(i, k)
big = {}
for i in range(2000): big[str(i)] = i
for i in range(0, 2000, 2): del big[str(i)]
print(len(big), big["1999"], "0" in big, list(big)[:3])
order = {}
order["z"] = 1; order["a"] = 2; order["m"] = 3
del order["z"]; order["z"] = 4
print(list(order))
def mutate():
    d = {"a": 1, "b": 2}
    try:
        for k in d:
            d[k + "x"] = 1
    except RuntimeError:
        return "RuntimeError"
    return len(d)
print(mutate())
s = {3, 1, 2, 3}
print(len(s), sorted(s), 3 in s, 9 not in s)
s.add(4); s.add(4); s.remove(1)
print(sorted(s))
a = {1, 2, 3}; b = {2, 3, 4}
print(sorted(a | b), sorted(a & b), sorted(a - b), sorted(a ^ b))
print(sorted(a.union(b)), sorted(a.intersection(b)), sorted(a.difference(b)))
print(sorted(a.symmetric_difference(b)))
print(a <= b, a >= b, {1, 2} <= a, {1, 2} < a, a > {1}, a == {3, 2, 1}, a != b)
print({1, 2}.issubset(a), a.issuperset({1}), a.isdisjoint({9}))
a |= {10}; a &= {1, 2, 10}; a -= {2}
print(sorted(a))
c = a.copy(); c.add(77)
print(sorted(a), sorted(c))
u = set(); print(len(u), bool(u), u)
u.update([1, 2], [3])
print(sorted(u))
print(sorted(set("hello")), sorted(set([1, 1, 2])), len(set(range(10))))
print({x % 3 for x in range(10)} == {0, 1, 2})
p = u.pop(); print(len(u))
u.clear(); print(len(u))
print({"a"}, {1: 1}, {})
st = {(1, 2), (1, 2), (3, 4)}
print(len(st), (3, 4) in st)
print(sorted({"b", "a"}.union("cd")))
print(len({1, 1.0, True}))
fz = frozenset([1, 2])
print(len(fz), 1 in fz)
print(dict.fromkeys(["a", "b"], 0))
print({"a": 1}.popitem()[0])
print(sorted({"a": 2, "b": 1}.items(), key=lambda kv: kv[1])[0][0])
words = "a b a c a b".split()
cnt = {}
for w in words: cnt[w] = cnt.get(w, 0) + 1
print(cnt, max(cnt, key=cnt.get))
