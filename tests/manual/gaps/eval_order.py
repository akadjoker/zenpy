def f(x):
    print(x)
    return x
def g(a, b, c): pass
g(f(1), c=f(3), b=f(2))
d = {f("k1"): f("v1"), f("k2"): f("v2")}
