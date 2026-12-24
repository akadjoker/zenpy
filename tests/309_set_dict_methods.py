# J62 C: the set and dict methods that were missing, with any iterable as argument.
s = {1, 2}
assert s.update([3, 4], (5,), {6: "x"}) is None
print(sorted(s))
s.update("ab")
print(len(s))
s = {1, 2, 3, 4, 5, 6}
assert s.intersection_update([1, 2, 3, 9], range(3)) is None
print(sorted(s))
s = {1, 2, 3, 4}
s.difference_update({1}, [2])
print(sorted(s))
s.symmetric_difference_update([4, 5, 5])
print(sorted(s))
s.symmetric_difference_update(s)
print(s)

a = {1, 2, 3}
print(sorted(a.union([4], range(5, 7))), sorted(a.intersection(range(2, 9))), sorted(a.difference([1], (2,))))
print(sorted(a.symmetric_difference([3, 4])), sorted(a.copy()), sorted(a.union()), sorted(a))
print(a.issubset(range(9)), a.issuperset([1, 2]), a.isdisjoint([7]), a.isdisjoint("123"), a.issubset({1}))

s = set(range(1000))
total = 0
while s:
    total += s.pop()
print(total, len(s))
work = {0}
seen = set()
while work:
    n = work.pop()
    seen.add(n)
    for m in (n * 2 + 1, n * 2 + 2):
        if m < 500 and m not in seen:
            work.add(m)
print(len(seen), sum(seen))

d = {"a": 1, "b": 2, "c": 3}
k, v = d.popitem()
print(k, v, d)
d["z"] = 26
print(list(d.popitem()), d, len(d))
big = {}
for i in range(3000):
    big[i] = str(i)
out = 0
while big:
    out += big.popitem()[0]
print(out, big)
big["again"] = 1
print(big)

print(dict.fromkeys("abc"), dict.fromkeys([1, 2], 0), dict.fromkeys(range(2), "x"))
print(list(dict.fromkeys([3, 1, 3, 2, 1])))
d = {"a": 1}
d.update([("b", 2), ["c", 3]])
d.update(zip("de", [4, 5]), f=6)
d.update()
print(d)
xs = [1]
xs.extend(range(3))
xs.extend(n * n for n in (3, 4))
xs.extend({"k": 1})
xs.extend(xs)
print(xs)
print([1, 2, 1, 2].index(1, 1), [1, 2, 1, 2].index(2, 0, 2), [5, 6, 7].index(7, -1))


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


print(message(lambda: set().pop()))
print(message(lambda: {}.popitem()))
print(message(lambda: [1, 2].index(1, 1)))
print(message(lambda: {1}.update(5)))
print(message(lambda: {}.update(5)))
print(message(lambda: [].extend(5)))
print(message(lambda: {1}.nothing()))
print(message(lambda: dict.fromkeys()))


class Odd:
    def __init__(self, n):
        self.n = n

    def __hash__(self):
        if self.n == 3:
            raise ValueError("no hash for 3")
        return self.n

    def __eq__(self, other):
        return self.n == other.n


print(message(lambda: set().update([Odd(1), Odd(3)])))
print(message(lambda: dict.fromkeys([Odd(3)])))
print(len({Odd(1)}.union([Odd(1), Odd(2)])))
