a, (b, c) = 1, (2, 3)
[d, [e, f]] = [4, [5, 6]]
for i, (j, k) in enumerate(zip("ab", "cd")):
    print(i, j, k)
print(a, b, c, d, e, f)
(x, *y), z = [1, 2, 3], 4
print(x, y, z)
