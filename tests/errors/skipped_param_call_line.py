# expect: [line 8] Error at '(': f(): falta o argumento 'b' (sem valor por omissão)
def f(a, b, c=1):
    return a + b + c


def g():
    x = 1
    return f(x, c=2)


print(g())
