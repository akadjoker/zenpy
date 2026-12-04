# What nested functions see of their enclosing function: the variable itself
# (not a copy taken at the def), as long as it is declared before the def.
def outer():
    x = 1
    def read():
        return x
    x = 2                 # the closure reads the variable, not the value at the def
    return read()
assert outer() == 2

def counter():
    n = 0
    def inc():
        nonlocal n
        n += 1
    inc(); inc()
    return n
assert counter() == 2

def declared_first():
    f = None              # declared before the def: the nested function may use it
    def use():
        return f
    f = 7
    return use()
assert declared_first() == 7

def mutual():
    done = []
    def a(n):
        done.append(n)
        return n
    def b(n):
        return a(n) + 1
    return b(4)
assert mutual() == 5
print("ok")

# a lambda inside a comprehension reads the comprehension's variable (the
# parse is tried and rolled back before the variable exists)
def comp():
    adders = [lambda x: x + i for i in range(3)]
    pairs = {k: (lambda: k) for k in range(2)}
    return [f(10) for f in adders], pairs[1]()
r = comp()
assert r[1] == 1 and len(r[0]) == 3
print("ok2")
