def g():
    yield 3
    yield 1
a, b = g()
def f(x, y): return x - y
print(a, b, f(*g()))
