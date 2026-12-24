for bad in (lambda: abs(x=1), lambda: len(obj=[1]), lambda: print(1, foo=2)):
    try:
        bad()
        print("accepted")
    except TypeError:
        print("TypeError")
