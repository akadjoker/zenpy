def f(a, **kw): return a
for bad in (lambda: f(1, a=2), lambda: f(), lambda: f(1, 2)):
    try:
        print(bad())
    except TypeError:
        print("TypeError")
