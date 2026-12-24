xs = [1, 0]
xs[0], xs[xs[0]] = 5, 7
print(xs)
i = 0
i, xs[i] = 1, 9
print(i, xs)
a = [2, 0, 1]
a[0], a[a[0]] = a[a[0]], a[0]
print(a)
