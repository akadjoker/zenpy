# expect: cannot be the parameter of a lambda
g = lambda self: self
print(g(1))
