# expect: RecursionError
def k(x):
    return sorted([x], key=k)
sorted([1, 2], key=k)
