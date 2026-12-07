# expect: RecursionError
f = lambda n: f(n + 1)
list(map(f, [1]))
