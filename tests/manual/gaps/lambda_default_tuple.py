pairs = [(2, "b"), (1, "a")]
pairs.sort(key=lambda p: (p[0], p[1]))
print(pairs[0][1], sorted(pairs, key=lambda p: (-p[0], p[1]))[0][1])
