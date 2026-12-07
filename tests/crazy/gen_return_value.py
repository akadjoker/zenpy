def g():
    yield 1
    return 5
it = g()
print(list(it), list(it))
