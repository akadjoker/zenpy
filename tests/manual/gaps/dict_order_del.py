d = {i: i for i in range(5)}
del d[1]; del d[3]
d[1] = 1
d[5] = 5
print(d, list(d), list(d.values()), list(d.items()))
d.pop(0); d[0] = 0
print(d, list(reversed(d)))
