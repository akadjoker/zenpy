# Adding entries to a dict or a set while walking it used to never end: now it is a RuntimeError.
# Changing values, removing entries and walking a copy still work.

def grows(walk):
    n = []
    try:
        walk(n)
    except RuntimeError as e:
        assert "changed size during iteration" in str(e), str(e)
        return len(n)
    return -1

def over_dict(n):
    d = {"a": 1}
    for k in d:
        d[k + "x"] = 1
        n.append(k)

def over_set(n):
    s = {1}
    for v in s:
        s.add(v + 1)
        n.append(v)

def over_iter(n):
    d = {"a": 1, "b": 2}
    for k in iter(d):
        d["new" + k] = 1
        n.append(k)

assert grows(over_dict) == 1
assert grows(over_set) == 1
assert grows(over_iter) == 1

d = {"a": 1, "b": 2, "c": 3}
seen = []
for k in d:
    d[k] = d[k] * 10
    seen.append(k)
assert seen == ["a", "b", "c"] and d["c"] == 30

for k in d:
    if k != "a":
        del d[k]
assert len(d) == 1

d = {"a": 1}
for k in d.keys():
    d[k + "x"] = 1
assert len(d) == 2

empty = {}
for k in empty:
    empty["x"] = 1
assert len(empty) == 0

# nested walks of the same table, and a walk after it grew
s = {1, 2, 3}
pairs = 0
for a in s:
    for b in s:
        pairs += 1
assert pairs == 9
s.add(4)
total = 0
for v in s:
    total += v
assert total == 10

def keys_of(t):
    for k in t:
        yield k

g = keys_of({"p": 1, "q": 2})
assert next(g) == "p" and next(g) == "q"
assert sorted({"b": 1, "a": 2}) == ["a", "b"]
assert list({3, 4}) == [3, 4]
print("ok")
