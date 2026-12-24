import itertools as it
from itertools import count, islice, chain, takewhile, groupby


def rows(x):
    return [list(r) for r in x]


print(list(islice(count(), 5)), list(islice(count(10, -3), 4)), list(islice(count(0.5, 0.25), 3)))
print(list(islice(it.cycle("ab"), 5)), list(it.cycle([])), list(it.repeat("x", 3)), list(it.repeat(1, -2)))
print(list(chain([1], (2, 3), "ab", range(2))), list(chain()), list(chain.from_iterable([[1], [], [2]])))
src = iter(range(20))
print(list(islice(src, 0)), next(src), list(islice(src, 5, 2)), next(src), list(islice(src, 1, 6, 3)), next(src))
print(list(islice(range(10), None)), list(islice(range(10), 7, None)), list(islice(range(10), None, None, 4)))
print(list(it.accumulate([1, 2, 3])), list(it.accumulate([], initial=5)), list(it.accumulate([1, 2], initial=10)))
print(list(it.accumulate([3, 1, 4, 1], max)), list(it.accumulate([[1], [2]])), list(it.accumulate(iter([]))))
print(rows(it.product("ab", [1, 2])))
print(rows(it.product()), rows(it.product([1], [])), rows(it.product([0, 1], repeat=2)), rows(it.product([1], repeat=0)))
print(rows(it.permutations("abc", 2)))
print(rows(it.permutations(range(3))), rows(it.permutations([], 0)), rows(it.permutations([1], 2)))
print(rows(it.combinations(range(4), 2)), rows(it.combinations([1], 2)), rows(it.combinations([1, 2], 0)))
print(rows(it.combinations_with_replacement("abc", 2)), rows(it.combinations_with_replacement([], 0)))
print([[k, list(g)] for k, g in groupby("aaabccaa")])
print([[k, list(g)] for k, g in groupby(["a", "A", "b", "B", "a"], key=lambda s: s.lower())])
print([k for k, g in groupby([None, None, 1, 1.0, True, 2])])
kept = [g for k, g in groupby([1, 1, 2, 2])]
print([list(g) for g in kept], list(groupby([])))
print(rows(it.zip_longest("abc", "x", [])), rows(it.zip_longest([1], [2, 3], fillvalue=0)), list(it.zip_longest()))
print(list(it.starmap(pow, [[2, 3], [3, 2]])), list(it.starmap(max, ["ab", [4, 9, 1]])))
print(list(takewhile(lambda v: v < 3, [1, 2, 3, 1])), list(it.dropwhile(lambda v: v < 3, [1, 2, 3, 1])))
print(list(it.filterfalse(None, [0, 1, "", "a", None])), list(it.filterfalse(lambda v: v % 2, range(8))))
print(rows(it.pairwise("abcd")), rows(it.pairwise([1])), rows(it.batched("abcdefg", 3)), rows(it.batched([], 2)))
a, b = it.tee(iter(range(5)))
print(next(a), next(a), next(b), list(a), list(b))
a, b, c = it.tee("xy", 3)
print(list(a), list(b), list(c), list(it.tee([1], 0)))
print(list(it.compress("abcdef", [1, 0, 1, 0, 1])))

# six nested iterators over an endless source
six = islice(
    it.accumulate(
        takewhile(lambda v: v < 1000,
                  it.filterfalse(lambda v: v % 3 == 0,
                                 chain.from_iterable(
                                     # not zip() or map(): zen reads their input at once
                                     it.starmap(lambda v: [v, v + 1], it.batched(count(0, 2), 1)))))), 1, 12, 2)
print(list(six))


# laziness: what each step reads from its input
def noisy(n):
    for i in range(n):
        print("read", i)
        yield i


print("make")
lazy = it.takewhile(lambda v: v < 2, islice(chain(noisy(5), noisy(5)), 1, None))
print("made")
for v in lazy:
    print("got", v)


# a generator left half way stays usable
def numbers():
    n = 0
    # not "while True": see the zen compiler bug in tarefas/J60_log.md
    while n < 1000000:
        n += 1
        yield n


g = numbers()
for v in islice(g, 3):
    pass
for v in g:
    break
print(v, next(g), list(islice(g, 2)))
c = chain([1, 2, 3])
for v in c:
    break
print(v, next(c), list(c))


class Up:
    def __init__(self, n):
        self.i = 0
        self.n = n

    def __iter__(self):
        return self

    def __next__(self):
        if self.i >= self.n:
            raise StopIteration
        self.i += 1
        return self.i


print(list(islice(Up(9), 2, 5)), rows(it.pairwise(Up(3))), list(chain(Up(2), Up(2))), rows(it.batched(Up(5), 2)))
print(sum(chain([1], [2])), "-".join(chain("ab", "cd")), max(islice(count(), 4)), 3 in chain([1], [3]))

for f in [lambda: it.islice([1], -1), lambda: it.islice([1], -1, 2), lambda: it.islice([1], 0, 1, 0),
          lambda: it.permutations([1], -1), lambda: it.combinations([1], -1), lambda: it.product([1], repeat=-1),
          lambda: it.batched([1], 0), lambda: it.tee([1], -1)]:
    try:
        f()
    except ValueError as e:
        print("ValueError", e)
for f in [lambda: it.count("a"), lambda: it.repeat(1, "a"), lambda: chain(1).__next__(), lambda: it.cycle(5),
          lambda: it.accumulate([1], nope=1)]:
    try:
        f()
    except TypeError:
        print("TypeError")
