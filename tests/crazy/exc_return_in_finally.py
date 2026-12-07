def f():
    try:
        raise ValueError("x")
    finally:
        return 5
print(f())
def g():
    for i in range(3):
        try:
            return i
        finally:
            if i == 0:
                continue
    return 9
print(g())
