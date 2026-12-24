try:
    raise ValueError("x") from KeyError("y")
except ValueError as v:
    print(v.__cause__)
