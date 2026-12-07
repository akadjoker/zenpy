# hash of floats outside int64 (undefined behaviour in the int conversion, found by fuzz_zen) and equal int/float keys
d = {float("inf"): 1, float("-inf"): 2, 1e300: 3, -1e300: 4}
print(d[float("inf")], d[float("-inf")], d[1e300], d[-1e300])
big = 9220000000000000000
f = 9.22e18
print(f == big, hash(f) == hash(big), {big: "int"}.get(f), {f: "float"}.get(big))
print(len({f, big}), len({2.0 ** 62, 2 ** 62}), 2 ** 62 in {2.0 ** 62})
s = set()
s.add(float("nan"))
print(len(s), hash(float("inf")) == hash(float("inf")))
