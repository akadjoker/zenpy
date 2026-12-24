def f(x):
    print("f", x)
    return x
m = map(f, [1, 2, 3])
for v in m:
    print(v)
    break
