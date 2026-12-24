s = "a b"
for bad in (lambda: s.split(" ", 1, 2), lambda: s.replace("a"), lambda: [1].count()):
    try:
        print(bad())
    except TypeError:
        print("TypeError")
