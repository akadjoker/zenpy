# `a = b = v` inside a function makes both names locals: `b` was written as a module global and the local read None
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

b = 3

def f():
    a = b = 1e30
    b = min(b, 2.0)
    return [a, b]

check(f(), [1e30, 2.0])
check(b, 3)

def g():
    global b
    a = b = 9
    return a

check(g(), 9)
check(b, 9)

class C:
    def m(self):
        x = y = z = 2
        y = y + 1
        return [x, y, z]

check(C().m(), [2, 3, 2])

def h(xs):
    lo = hi = xs[0]
    for v in xs:
        lo = min(lo, v)
        hi = max(hi, v)
    return [lo, hi]

check(h([4, 1, 7, 3]), [1, 7])
print("ok")
