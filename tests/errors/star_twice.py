# expect: * argument may appear only once
def f(a="x", *x, *y):
    return a
print(f())
