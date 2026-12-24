def outer():
    n = 0
    def inner():
        n += 1
        return n
    try:
        print(inner(), n)
    except UnboundLocalError:
        print("UnboundLocalError")
outer()
