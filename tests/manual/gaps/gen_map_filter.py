def g():
    yield 1
    yield 2
print(list(map(lambda v: v + 1, g())))
print(list(filter(lambda v: v > 1, g())))
print("".join(str(v) for v in g()), min(g()), list(enumerate(g())), len(set(g())), list(reversed(list(g()))))
