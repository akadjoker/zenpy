# expect: line 11, in g
# The frame above says the line of its call, not the line after it.
def f(x):
    y = x
    return y.missing


def g():
    a = 1
    b = 2
    f(a)
    b = 3
    return b


g()
