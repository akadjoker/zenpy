print([a for a, b in [[1, 2, 3]]])
try:
    print([b for a, b in [[1]]])
except ValueError:
    print("ValueError")
