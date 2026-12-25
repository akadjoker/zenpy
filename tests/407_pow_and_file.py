# ** past 64 bits: exact when the same expression brings it back, a float beside a float, else an OverflowError.
# __file__ from the root on, __import__ of a written name, `in d.keys()`.
import math

print(10**30 % 7, (-10) ** 31 % 7, 3**500 % 1000003, 2**64 % -5, 7**77 % (2**31 - 1))
print(2**63 - 1, -2**63, 2**64 // 3, (2**64 + 5) % 1000, 2**64 >> 3, (2**65 - 1) & 0xFFFF, 10**20 // 10**5)
print(1 / 2**64, 0.5 * 2**64, 1.0 / 2**200, 2**64 * 0.25, 3 / 10**25, 2**64 / 2.0, 2**70 / 4, 2**64 - 0.5)
m = 97
e = 100
print(5**e % m, (5**e + 3) % 7 if e < 20 else "big", pow(5, 1000, m), 9**19)


def grow(x, y):
    n = 2
    n **= 10
    return x**y % n, (x**y) % (y + 1)


print(grow(12345, 20))
for wrong in (lambda: 9**20, lambda: 2**64, lambda: (-3) ** 41, lambda: 10**400, lambda: 7**e):
    try:
        print(wrong() > 0 and wrong().bit_length() < 64)
    except OverflowError as error:
        print(False)
print(2.0**70, 2**-2, (-8) ** 3, 0**0, True**5, 10.0**20)

import os.path
print(os.path.isabs(__file__), os.path.exists(__file__), os.path.basename(__file__).split(".")[0])
print(__import__("math").sqrt(16), __import__("bisect").bisect([1, 2, 3], 2))

d = {"a": 1, 2: "b"}
ks = d.keys()
print("a" in d.keys(), "b" in d.keys(), 2 not in d.keys(), "a" in ks, sorted(map(str, ks)))
k = "a"
k = k in d.keys()
print(k, [x for x in ("a", "z") if x in d.keys()])
s = set(range(10))
t = s
s &= {3, 4, 50}
s ^= {4, 5}
print(sorted(t), t is s, sorted({1, 2, 3, 4} & {4, 3, 9}))
