def g():
    yield 1
try:
    print(1 in g())
except TypeError as e:
    print(e)
