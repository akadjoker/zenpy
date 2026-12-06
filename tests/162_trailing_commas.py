# a trailing comma in a call, a def and a class base list, as black-style code writes them
def f(a, b):
    return a + b

def g(
    a,
    b=2,
):
    return a * b

def h(a, *args,):
    return a + len(args)

def k(a, **kw,):
    return a + len(kw)

class P:
    def __init__(self, x, y,):
        self.x = x
        self.y = y
    def add(self, o,):
        return P(self.x + o.x, self.y + o.y,)

assert f(1, 2,) == 3
assert f(
    1,
    2,
) == 3
assert g(3,) == 6 and g(3, b=4,) == 12
assert h(1, 2, 3,) == 3
assert k(1, z=2,) == 2
p = P(1, 2,).add(P(3, 4,),)
assert p.x == 4 and p.y == 6
assert max(1, 2,) == 2 and len([1, 2,],) == 2
assert {1: 2,}[1] == 2 and (1, 2,)[1] == 2
vals = [f(1, 2,), f(3, 4,),]
assert vals == [3, 7]
print("ok")
