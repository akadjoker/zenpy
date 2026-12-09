# expect: cannot be the parameter of a function outside a class
def f(self):
    return self

print(f(1))
