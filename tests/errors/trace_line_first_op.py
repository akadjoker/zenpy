# expect: line 4, in f
# The first instruction of the function fails: this was "line 0".
def f(x):
    return x // 0


f(1)
