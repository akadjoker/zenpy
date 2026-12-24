def deco(f):
    def w(*a, **kw):
        print("call")
        return f(*a, **kw)
    return w
@deco
@deco
def add(a, b=1): return a + b
print(add(1, b=2))
