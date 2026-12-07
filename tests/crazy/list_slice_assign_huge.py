xs = list(range(5))
M = 9223372036854775807
xs.insert(M, 9)
xs.insert(-M - 1, 8)
print(xs)
print(xs[M:], xs[:-M - 1], xs[::M])
