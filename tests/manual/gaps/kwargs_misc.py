def f(a, b=2, *r, **kw): return (a, b, list(r), sorted(kw))
print(f(1), f(1, 3, 4, z=1, y=2), f(b=5, a=1), f(*[1, 2, 3]), f(**{"a": 1, "q": 2}))
