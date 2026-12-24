a = {1: [1]}; b = dict(a); c = a.copy()
b[2] = 2; c[1].append(2)
print(a, b, c)
