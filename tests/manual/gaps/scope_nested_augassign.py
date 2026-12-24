def f():
    n = 0
    def g():
        n += 1
    try:
        g()
    except UnboundLocalError:
        print("UnboundLocalError")
    return n
print(f())
