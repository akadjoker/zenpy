def f(x, acc=[]):
    acc.append(x)
    return acc
print(f(1), f(2))
def g(a, b=len("ab"), c=None): return (a, b, c)[1]
print(g(1))
n = 1
def h(v=n): return v
n = 2
print(h())
