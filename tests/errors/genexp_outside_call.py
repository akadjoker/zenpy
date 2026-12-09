# expect: a generator expression is only supported as the argument of a call
xs = [1, 2, 3]
g = (x * 2 for x in xs if x > 1)
print(list(g))
