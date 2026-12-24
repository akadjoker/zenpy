x = 1
del x
try:
    print(x)
except NameError:
    print("NameError")
