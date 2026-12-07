# expect: RecursionError
def g(n):
    for x in g(n + 1):
        yield x
    yield n
for x in g(0):
    pass
