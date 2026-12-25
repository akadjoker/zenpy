# J66: many small calls, where making the iterator is what costs
total = 0
for i in range(40000):
    a, b = map(int, ("3", "4"))
    x, y = zip((1, 2), (a, b))
    total += x[1] + y[1] + sum(map(abs, (a, -b)))
    for v in reversed((a, b)):
        total += v
print(total)
