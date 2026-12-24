try:
    raise ValueError("a")
except ValueError as e:
    pass
try:
    print(e)
except NameError:
    print("NameError")
