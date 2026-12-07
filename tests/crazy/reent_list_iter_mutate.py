xs = [1, 2, 3]
n = 0
for x in xs:
    if n < 10:
        xs.append(x)
    n += 1
print(n, len(xs))
ys = list(range(10))
for y in ys:
    ys.remove(y)
print(ys)
zs = [1, 2, 3]
for z in zs:
    zs.clear()
print(zs)
