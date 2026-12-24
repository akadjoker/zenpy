try:
    print(sorted([1, "a"]))
except TypeError:
    print("TypeError")
try:
    print(sorted([None, 1]))
except TypeError:
    print("TypeError")
