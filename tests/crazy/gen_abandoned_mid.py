def g():
    try:
        for i in range(10):
            yield i
    finally:
        pass
total = 0
for k in range(5000):
    for x in g():
        total += x
        if x == 3:
            break
print(total)
