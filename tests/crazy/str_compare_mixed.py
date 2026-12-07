for a, b in [("a", 1), (1, "a"), ("a", None), ([1], "a")]:
    try:
        print(a < b)
    except TypeError:
        print("TypeError")
print("a" == 1, "1" == 1, "" == None)
