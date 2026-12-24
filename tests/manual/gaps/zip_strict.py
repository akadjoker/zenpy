try:
    list(zip([1], [1, 2], strict=True))
except ValueError:
    print("ValueError")
