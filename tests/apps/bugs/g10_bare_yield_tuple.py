def g():
    yield 1, 2
for a, b in g():
    print(a + b)
