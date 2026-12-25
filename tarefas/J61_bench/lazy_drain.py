# J66: the same five given at once to a function that takes everything
def twice(x):
    return x * 2


xs = list(range(1000))
words = [str(x) for x in xs]
total = 0
for turn in range(60):
    total += len(list(map(str, xs)))
    total += sum(map(int, words))
    total += sum(list(map(twice, xs)))
    total += len(",".join(map(str, xs)))
    total += len(dict(zip(words, xs)))
    total += len(list(zip(xs, words)))
    total += len(list(enumerate(words)))
    total += len(list(filter(None, xs)))
    total += max(map(len, words))
    total += list(reversed(xs))[0]
    total += sorted(zip(words, xs))[0][1]
print(total)
