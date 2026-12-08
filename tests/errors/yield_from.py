# expect: 'yield from' is not supported
def g():
    yield from [1, 2]
print(list(g()))
