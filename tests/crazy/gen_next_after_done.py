def g():
    yield 1
it = g()
print(next(it))
for i in range(3):
    try:
        next(it)
    except StopIteration:
        print("stop", i)
print(next(it, "dflt"), list(it))
