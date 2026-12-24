def g():
    yield 1
    raise ValueError("in gen")
it = g()
try:
    for v in it:
        print(v)
except ValueError as e:
    print(e)
print(next(it, "done"))
