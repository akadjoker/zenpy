def g():
    yield 3
    yield 1
    yield 2
print(sorted(g()), sum(g()), max(g()), 1 in g(), any(g()), list(map(lambda v: v + 1, g())), list(enumerate(g())), set(g()) == {1, 2, 3}, "".join(str(v) for v in g()), min(g()), tuple(g())[0], list(reversed(list(g()))), list(filter(lambda v: v > 1, g())))
