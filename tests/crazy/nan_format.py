n = float("nan")
i = float("inf")
print(n, -n, i, -i, str(n), repr(i), f"{n:.2f}", f"{i:10.3f}", "%f" % n, "%d" % 5)
print(1e308 * 10, -1e308 * 10, 1e-320, 5e-324 / 2)
