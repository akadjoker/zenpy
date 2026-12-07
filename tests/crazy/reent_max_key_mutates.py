xs = [3, 1, 2]
def k(x):
    xs.clear()
    return x
print(max(xs, key=k), min([5, 4], key=lambda v: -v))
