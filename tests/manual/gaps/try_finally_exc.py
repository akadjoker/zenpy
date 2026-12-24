def f():
    try:
        raise ValueError("a")
    finally:
        return "swallowed"
print(f())
def g():
    try:
        try:
            raise KeyError("k")
        finally:
            print("inner")
    except KeyError as e:
        print("outer", e)
g()
