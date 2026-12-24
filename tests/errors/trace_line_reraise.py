# expect: line 9, in g
def f(x):
    raise ValueError("low")


def g(x):
    try:
        y = x
        f(y)
    except KeyError:
        y = 2
    return y


g(1)
