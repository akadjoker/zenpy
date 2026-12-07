# expect: RecursionError
def f():
    try:
        raise ValueError("x")
    except ValueError:
        f()
f()
