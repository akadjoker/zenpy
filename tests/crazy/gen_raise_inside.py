def g():
    yield 1
    raise ValueError("in gen")
    yield 2
it = g()
print(next(it))
try:
    next(it)
except ValueError as e:
    print("caught", e)
try:
    next(it)
except StopIteration:
    print("stop")
