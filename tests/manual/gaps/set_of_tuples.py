s = {(1, 2), (1, 2)}
print(len(s), (1, 2) in s, [1, 2] == (1, 2))
try:
    s.add([3])
    print("added")
except TypeError:
    print("TypeError")
