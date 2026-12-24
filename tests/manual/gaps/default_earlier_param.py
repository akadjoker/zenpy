def f(a, b=None):
    b = b or a
    return b
print(f(1), f(1, 0), f(1, []))
