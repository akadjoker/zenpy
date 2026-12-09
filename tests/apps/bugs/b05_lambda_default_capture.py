adders = [lambda x, k=k: x + k for k in range(5)]
print([f(10) for f in adders])
