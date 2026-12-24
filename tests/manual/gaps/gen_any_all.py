def g():
    yield 0
    yield 1
print(any(g()), all(g()))
