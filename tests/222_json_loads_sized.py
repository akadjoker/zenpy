# json.loads builds each object and array at its final size (J48): order, repeated keys, nesting and growth after it.
# Expected values from CPython 3.
import json

# a repeated key keeps its first position and its last value
r = json.loads('{"a": 1, "b": 2, "a": 3}')
assert list(r.items()) == [("a", 3), ("b", 2)]
assert len(r) == 2

# empty and nested containers
r = json.loads('[[], {}, [1, [2, [3]]], {"x": {"y": {}}}]')
assert r == [[], {}, [1, [2, [3]]], {"x": {"y": {}}}]
assert len(r[0]) == 0 and len(r[1]) == 0
assert r[3]["x"]["y"] == {}

# an object bigger than one table step keeps insertion order
big = "{" + ", ".join('"k%d": %d' % (i, i) for i in range(40)) + "}"
r = json.loads(big)
assert len(r) == 40
assert list(r)[:3] == ["k0", "k1", "k2"]
assert list(r)[-1] == "k39"
assert r["k17"] == 17

# arrays of several sizes
r = json.loads("[1, 2, 3, 4, 5, 6, 7, 8, 9]")
assert r == [1, 2, 3, 4, 5, 6, 7, 8, 9]
r = json.loads("[" + ",".join(str(i) for i in range(100)) + "]")
assert sum(r) == 4950 and len(r) == 100

# the results grow and change like any list or dict
r = json.loads('{"a": [{"b": 1, "c": [1, 2]}, {"b": 2, "c": []}], "d": "e"}')
assert r == {"a": [{"b": 1, "c": [1, 2]}, {"b": 2, "c": []}], "d": "e"}
r["a"][1]["c"].append(7)
for i in range(20):
    r["a"][0]["k%d" % i] = i
    r["a"].append(i)
del r["d"]
assert r["a"][1]["c"] == [7]
assert len(r["a"][0]) == 22
assert len(r["a"]) == 22
assert list(r) == ["a"]
small = json.loads('{"x": 1}')
small["y"] = 2
small["z"] = 3
assert list(small.items()) == [("x", 1), ("y", 2), ("z", 3)]
print("ok")
