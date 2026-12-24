def f(*a): return sum(a)
xs = [1, 2]
print(f(0, *xs), max(*xs), print(*xs, sep="-") is None) if False else f(0, *xs)
