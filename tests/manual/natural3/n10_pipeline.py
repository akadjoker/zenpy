"""Generator pipelines with itertools, like a set of Unix filters."""
import io
import itertools as it
import string
from collections import Counter, deque
from contextlib import suppress
from operator import attrgetter, itemgetter

READINGS = """\
# station, day, temperature, rain
porto, 1, 11.5, 3.2
porto, 2, 12.0, 0
porto, 3, , 1.1
faro, 1, 17.5, 0
faro, 2, 18.25, 0
faro, 3, 16, 12.4

evora, 1, 9.75, 0.1
evora, 2, n/a, 0
evora, 3, 14.5, 7
"""


class Reading:
    __slots__ = ("station", "day", "temperature", "rain")

    def __init__(self, station, day, temperature, rain):
        self.station = station
        self.day = int(day)
        self.temperature = temperature
        self.rain = rain

    def __repr__(self):
        return f"{self.station}/{self.day}"


def read(handle):
    for line in handle:
        line = line.rstrip("\n")
        if line and not line.startswith("#"):
            yield [cell.strip() for cell in line.split(",")]


def number(text, default=None):
    with suppress(ValueError):
        return float(text)
    return default


def convert(rows):
    for station, day, temperature, rain in rows:
        yield Reading(station, day, number(temperature), number(rain, 0.0))


def tee_count(items, counter, name):
    for item in items:
        counter[name] += 1
        yield item


def window(items, size):
    items = iter(items)
    seen = deque(it.islice(items, size), maxlen=size)
    if len(seen) == size:
        yield tuple(seen)
    for item in items:
        seen.append(item)
        yield tuple(seen)


def chunked(items, size):
    items = iter(items)
    while chunk := list(it.islice(items, size)):
        yield chunk


def primes():
    """An endless sieve."""
    composites = {}
    for n in it.count(2):
        factors = composites.pop(n, None)
        if factors is None:
            yield n
            composites[n * n] = [n]
        else:
            for p in factors:
                composites.setdefault(n + p, []).append(p)


def running_mean():
    total = count = 0
    value = None
    while True:
        value = yield value
        if value is None:
            return total / count if count else 0
        total += value
        count += 1
        value = total / count


def averaged(values):
    mean = running_mean()
    next(mean)
    for v in values:
        yield round(mean.send(v), 3)
    try:
        mean.send(None)
    except StopIteration as stop:
        yield "end", stop.value


def flatten(items):
    for item in items:
        if isinstance(item, (list, tuple)):
            yield from flatten(item)
        else:
            yield item


def caesar(text, shift):
    a = string.ascii_lowercase
    table = str.maketrans(a + a.upper(), a[shift:] + a[:shift] + (a[shift:] + a[:shift]).upper())
    return text.translate(table)


def main():
    counts = Counter()
    raw = tee_count(read(io.StringIO(READINGS)), counts, "rows")
    good = (r for r in convert(raw) if r.temperature is not None)
    good = tee_count(good, counts, "good")
    print("nothing read yet:", dict(counts))

    for station, group in it.groupby(good, key=attrgetter("station")):
        group = list(group)
        warmest = max(group, key=attrgetter("temperature"))
        print(f"{station:>6}: {len(group)} days, warmest {warmest} ({warmest.temperature}), rain {sum(r.rain for r in group):.1f}")
    print(dict(counts), counts.total())

    print(list(it.takewhile(lambda p: p < 40, primes())))
    print(next(p for p in primes() if p % 100 == 1), list(it.islice(primes(), 5, 12, 2)))
    twins = ((a, b) for a, b in it.pairwise(primes()) if b - a == 2)
    print(list(it.islice(twins, 4)))
    print([sum(w) for w in window([1, 5, 2, 8, 3], 3)], list(window("ab", 3)))
    print(list(chunked("abcdefg", 3)), list(it.accumulate([3, 1, 4, 1, 5], max)), list(it.accumulate(range(1, 6), initial=100)))
    print(list(averaged([10, 20, 60])))
    print(list(flatten([1, [2, (3, [4, []]), "five"], 6])))
    print(list(it.zip_longest("abc", [1], fillvalue="-")), list(it.compress("abcdef", [1, 0, 1, 0, 1, 1])))
    print(["".join(p) for p in it.permutations("abc", 2)], len(list(it.combinations(range(6), 3))), list(it.product("ab", [0, 1]))[:3])
    print(list(it.dropwhile(str.isspace, "  x y")), list(it.filterfalse(None, [0, 1, "", "a"])), list(it.starmap(pow, [(2, 5), (3, 2)])))

    words = "the quick brown fox jumps over the lazy dog and the quick cat".split()
    ranked = sorted(Counter(words).items(), key=lambda kv: (-kv[1], kv[0]))
    print(ranked[:3], *map(itemgetter(0), ranked[3:5]))
    index = {}
    for i, w in enumerate(words):
        index.setdefault(len(w), {}).setdefault(w, []).append(i)
    print({k: dict(sorted(v.items())) for k, v in sorted(index.items()) if len(v) > 1})
    print(caesar("Hello, World!", 3), caesar(caesar("Hello", 3), 23))
    colours = it.cycle(["red", "green"])
    print([(n, c) for n, c in zip(range(5), colours)], next(colours))
    a, b = it.tee(x * x for x in range(4))
    print(sum(a), [*b], *it.chain("xy", [1], {"k": 2}), sep=" / ")


if __name__ == "__main__":
    main()
