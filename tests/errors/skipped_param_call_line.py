# expect: [line 8] Error at '(': TypeError: f() missing 1 required positional argument: 'b'
def f(a, b, c=1):
    return a + b + c


def g():
    x = 1
    return f(x, c=2)


print(g())
