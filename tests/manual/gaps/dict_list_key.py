d = {}
try:
    d[[1]] = 2
    print("stored")
except TypeError:
    print("TypeError")
