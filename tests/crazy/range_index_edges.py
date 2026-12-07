r = range(0, 100, 7)
print(r[3], r[-1], r[-15], 49 in r, 50 in r, r.index(49) if hasattr(r, "index") else 7)
try:
    r[15]
except IndexError:
    print("IndexError")
try:
    r[-16]
except IndexError:
    print("IndexError2")
print(list(range(10))[2:8:3], list(range(10))[::-1][:3], 3.0 in range(5), 3.5 in range(5), True in range(2), "a" in range(3))
print(range(5, -5, -3)[-1], -2 in range(5, -5, -3), -4 in range(5, -5, -3), 5 in range(5, -5, -3))
