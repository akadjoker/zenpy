xs = [1, 2, 3, 4]
for x in xs:
    if x % 2 == 0:
        xs.remove(x)
    elif x == 1:
        xs.append(6)
print(xs)
