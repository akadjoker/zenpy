# expect: compile-error|RuntimeError
# A bare raise after the handler ended: zen refuses it when it compiles, CPython raises RuntimeError.
def f():
    try:
        raise ValueError("v")
    except ValueError:
        pass
    raise
f()
