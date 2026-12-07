xs = list(range(20))
def k(x):
    xs.append(x)
    del xs[0]
    return -x
r = sorted(xs, key=k)
print(r[:3], len(r))
