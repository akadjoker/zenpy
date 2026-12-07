# stress-every: 1
def g(n):
    acc = []
    for i in range(n):
        acc.append([i] * 3)
        yield acc[-1]
s = 0
for v in g(200):
    s += v[0]
print(s)
