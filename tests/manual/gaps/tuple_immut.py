t = (1, 2)
try:
    t[0] = 5
except TypeError:
    print("TypeError")
print(t[0])
