def f():
    class C:
        v = 1
    return C().v
print(f())
