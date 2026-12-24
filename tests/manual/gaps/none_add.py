try:
    print([1] + None)
except TypeError:
    print("TypeError")
