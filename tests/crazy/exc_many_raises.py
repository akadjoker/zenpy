c = 0
for i in range(200000):
    try:
        raise ValueError(i)
    except ValueError:
        c += 1
print(c)
