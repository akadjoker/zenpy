# Adding entries to a dict or a set while walking it used to never end and ate all
# the memory: the walk now stops where the table ended when it began and then
# raises RuntimeError. Changing values, removing entries of a dict and walking a copy
# work; a set whose size changes raises, as in CPython (tests/172).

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

def over_many(n):
    d = {i: i for i in range(100)}
    for k in d:
        for j in range(5):
            d[1000 + len(d)] = j
        n.append(k)

def over_cleared(n):
    d = {i: i for i in range(100)}
    for k in d:
        d.clear()
        n.append(k)

def over_cleared_and_refilled(n):
    d = {"a": 1, "b": 2}
    for k in d:
        d.clear()
        for j in range(50):
            d[j] = j
        n.append(k)

# a dict walks exactly the keys it had, then raises
assert grows(over_dict) == 1
assert grows(over_iter) == 2
assert grows(over_many) == 100
assert grows(over_cleared) == 1
assert grows(over_cleared_and_refilled) == 2
# a set walks its free nodes too, and raises at the end of the walk
assert grows(over_set) > 0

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

# leaving the walk before its end is not an error
for k in d:
    d["z"] = 1
    break
assert len(d) == 2

d = {"a": 1}
for k in d.keys():
    d[k + "x"] = 1
assert len(d) == 2

empty = {}
for k in empty:
    empty["x"] = 1
assert len(empty) == 0

# a cleared table is empty and usable, again and again
d = {i: i for i in range(40)}
s = {i for i in range(40)}
for r in range(3):
    d.clear()
    s.clear()
    assert len(d) == 0 and len(s) == 0 and 5 not in d and 5 not in s
    for k in d:
        assert False, "walked a cleared dict"
    for v in s:
        assert False, "walked a cleared set"
    for i in range(60):
        d["k" + str(i)] = [i]
        s.add("v" + str(i))
    assert len(d) == 60 and len(s) == 60 and d["k59"] == [59] and "v59" in s
    assert list(d)[0] == "k0"

def over_cleared_set(n):
    for v in s:
        s.clear()
        n.append(v)

assert grows(over_cleared_set) == 1 and len(s) == 0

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
