# expect: line 5, in f
# The failing line, not the one before it.
def f(x, z):
    y = 1
    return x // z


f(1, 0)
