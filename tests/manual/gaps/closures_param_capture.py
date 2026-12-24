def mk(n):
    def f():
        return n
    n += 1
    return f
print(mk(1)())
