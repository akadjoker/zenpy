for op in (lambda: 1 < "a", lambda: [1] < 2, lambda: None < None, lambda: max(1, "a")):
    try:
        print(op())
    except TypeError:
        print("TypeError")
