# J62 A4: the methods that change a container in place return None, so
# `xs = xs.reverse()` shows its mistake at once, as in CPython.
xs = [3, 1, 2]
assert xs.append(4) is None
assert xs.insert(0, 9) is None
assert xs == [9, 3, 1, 2, 4]
assert xs.reverse() is None
assert xs == [4, 2, 1, 3, 9]
assert xs.extend([5]) is None
assert xs.remove(5) is None
assert xs.sort() is None
assert xs == [1, 2, 3, 4, 9]
assert xs.clear() is None and xs == []

s = {1, 2}
assert s.add(3) is None
assert s.add(3) is None
assert s == {1, 2, 3}
assert s.discard(3) is None
assert s.discard(3) is None
assert s.remove(2) is None
assert s == {1}
assert s.clear() is None and len(s) == 0

d = {"a": 1}
assert d.update({"b": 2}) is None
assert d.clear() is None and d == {}

seen = set()
fresh = [x for x in [1, 2, 1, 3, 2] if not (x in seen or seen.add(x))]
assert fresh == [1, 2, 3]

try:
    s.add()
except TypeError as e:
    print(e)
print("ok")
