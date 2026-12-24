# expect: [line 11] Error at '(': TypeError: f() missing 1 required positional argument: 'b'
def f(a, b, c=1):
    return a + b + c


def g(x):
    return x


def h():
    return g(f(1,
               c=2))


print(h())
