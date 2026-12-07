def f():
    try:
        raise ValueError("a")
    finally:
        raise KeyError("b")
try:
    f()
except KeyError:
    print("KeyError")
except ValueError:
    print("ValueError")
