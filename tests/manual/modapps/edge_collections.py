from collections import Counter, defaultdict, OrderedDict, namedtuple, ChainMap


def show(f):
    try:
        print(f())
    except ValueError as e:
        print("ValueError:", e)
    except TypeError as e:
        print("TypeError:", e)
    except KeyError as e:
        print("KeyError:", e)
    except IndexError as e:
        print("IndexError:", e)


c = Counter("abracadabra")
c["z"] += 1
c["a"] += 2
print(c, c["q"], "q" in c, len(c), sorted(c), sum(c.values()), c.total())
print([k for k in c], [n for k, n in c.most_common(2)], c.most_common(0), "".join(c.elements()))
x = Counter(a=3, b=1, c=-2)
y = Counter({"a": 1, "b": 2, "d": -1})
print(x + y, x - y, y - x)
print(x == y, x != y, x <= y, x >= Counter(a=1), x < x, Counter(a=1) < x, Counter(a=1, b=0) == Counter(a=1))
x.update(["b", "b"])
x.update({"a": 10})
x.subtract(Counter("dd"))
print(x, x.pop("a"), x.get("a"), x.get("b"), max(x, key=x.get))
print(Counter(), Counter({"k": "text"}), Counter(c) == c, c.copy() is c, bool(Counter()))
show(lambda: Counter(a=1) + {"a": 1})

d = defaultdict(list)
d["x"].append(1)
d["y"].append(2)
d["x"].append(3)
print(d, len(d), d.get("no"), "no" in d, d == {"x": [1, 3], "y": [2]}, {"x": [1, 3], "y": [2]} == d)
n = defaultdict(int)
for ch in "hello":
    n[ch] += 1
print(n, defaultdict(set), defaultdict(None, {"a": 1}), defaultdict(int, a=2))
nested = defaultdict(lambda: defaultdict(int))
nested["a"]["b"] += 5
print(nested["a"], nested["a"]["b"], sorted(nested))
show(lambda: defaultdict(None)["q"])
show(lambda: defaultdict(5))
e = d.copy()
e["z"].append(9)
print(sorted(d), sorted(e), d.pop("x"), sorted(d.keys()))

o = OrderedDict()
o["a"] = 1
o["b"] = 2
o["c"] = 3
o.move_to_end("a")
print(o, list(o), list(reversed(o)))
o.move_to_end("c", last=False)
o.move_to_end("a", False)
print(o, o == {"b": 2, "c": 3, "a": 1}, o == OrderedDict([("b", 2), ("c", 3), ("a", 1)]), o == o.copy())
k, v = o.popitem()
j, w = o.popitem(last=False)
print(k, v, j, w, o, len(o), o.setdefault("z", 26), o.pop("z"))
del_me = OrderedDict(q=1)
show(lambda: o["nope"])
show(lambda: o.move_to_end("nope"))
show(lambda: OrderedDict().popitem())
print(OrderedDict(), del_me)

Point = namedtuple("Point", "x, y")
p = Point(1, y=2)
a, b = p
print(p, p.x, p[0], p[-1], a, b, len(p), list(p), sum(p), 2 in p)
print(p == (1, 2), (1, 2) == p, p == Point(1, 2), p != Point(2, 1), p < Point(1, 3), Point._fields == p._fields)
print(p._asdict(), p._replace(y=5), Point._make([7, 8]), [p], f"{p}", str(p))
seen = {Point(1, 2): "here"}
print(seen[p], Point(1, 2) in seen)
Row = namedtuple("Row", ["name", "qty", "count"], defaults=[1, 0])
print(Row("a"), Row("a", 2), Row._field_defaults, Row("a").count)
for bad in [lambda: Point(1), lambda: Point(1, 2, 3), lambda: Point(1, x=2), lambda: Point(1, z=3),
            lambda: Row(), lambda: Row(1, 2, 3, 4), lambda: p[2], lambda: namedtuple("P", "x x"),
            lambda: namedtuple("P", "_x"), lambda: namedtuple("P", "def"), lambda: namedtuple("1P", "x"),
            lambda: p._replace(z=1), lambda: Point._make([1])]:
    show(bad)
print(namedtuple("P", "a def a _b 1x", rename=True)(1, 2, 3, 4, 5))

base = {"colour": "red", "size": 1}
over = {"size": 2}
m = ChainMap(over, base)
print(m["size"], m["colour"], len(m), list(m), "colour" in m, m.get("no", 0), m)
m["colour"] = "blue"
child = m.new_child({"size": 3})
print(over, base, child["size"], child, len(child.maps), m == {"size": 2, "colour": "blue"})
show(lambda: m["no"])
show(lambda: m.pop("no"))
print(m.pop("size"), m["size"], ChainMap())
