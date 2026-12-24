def f(m):
    for r in m:
        for c in r:
            if c == 2: return r
    return None
print(f([[1], [2, 3]]))
