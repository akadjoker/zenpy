a = {1, 2, 3}; b = {2, 4}
print(sorted(a | b), sorted(a & b), sorted(a - b), sorted(a ^ b), a < b, {2} <= a, a >= {1}, {2} < a, a.isdisjoint(b), a == {3, 2, 1})
s = a.copy(); s.add(9); s.discard(1); s.discard(100)
print(sorted(s), sorted(a))
try:
    s.remove(100)
except KeyError:
    print("KeyError")
