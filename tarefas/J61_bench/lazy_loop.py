# J66: map, filter, zip and enumerate stepped by a `for`
def twice(x):
    return x * 2


def odd(x):
    return x % 2 == 1


xs = list(range(1000))
total = 0
for turn in range(100):
    for x in map(twice, xs):
        total += x
    for x in filter(odd, xs):
        total += x
    for i, x in enumerate(xs):
        total += i * x
    for a, b in zip(xs, xs):
        total += a - b
    for i, (a, b) in enumerate(zip(xs, xs)):
        total += i
print(total)
