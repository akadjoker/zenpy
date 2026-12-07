def f(n):
    if n == 0:
        raise ValueError("bottom")
    try:
        f(n - 1)
    except KeyError:
        pass
try:
    f(500)
except ValueError as e:
    print("caught", e)
