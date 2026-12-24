for f in (lambda: int("x"), lambda: [][0], lambda: 1/0, lambda: None + 1, lambda: {}.pop(1), lambda: float("y")):
    try:
        f()
    except Exception as e:
        print(type(e).__name__, e)
