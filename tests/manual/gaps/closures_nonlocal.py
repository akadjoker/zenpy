def counter():
    n = 0
    def inc():
        nonlocal n
        n += 1
        return n
    def get(): return n
    return inc, get
i, g = counter(); i(); i()
print(g())
def outer():
    x = 1
    def mid():
        def inner(): return x
        return inner
    x = 2
    return mid()()
print(outer())
