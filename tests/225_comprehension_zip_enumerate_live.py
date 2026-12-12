# zip() / enumerate() as the iterable of a comprehension or a generator argument are read as the loop runs,
# like the `for` statement (bug 145). Expected values from CPython 3.
v = [1, 1, 1, 1]


def up(i, x):
    if i + 1 < len(v):
        v[i + 1] += x
    return x


assert [up(i, x) for i, x in enumerate(v)] == [1, 2, 3, 4]
assert v == [1, 2, 3, 4]

w = [1, 1, 1, 1]


def up_w(i, x):
    if i + 1 < len(w):
        w[i + 1] += x
    return x


assert {up_w(i, x) for i, x in enumerate(w)} == {1, 2, 3, 4}

d = [1, 1, 1]


def up_d(i, x):
    if i + 1 < len(d):
        d[i + 1] += x
    return x


assert {i: up_d(i, x) for i, x in enumerate(d)} == {0: 1, 1: 2, 2: 3}

g = [1, 1, 1, 1, 1]


def up_g(i, x):
    if i + 1 < len(g):
        g[i + 1] += x
    return x


assert sum(up_g(i, x) for i, x in enumerate(g)) == 1 + 2 + 3 + 4 + 5

# a list the loop appends to is followed to its new end
grow = [1, 2]
seen = []
for n, x in enumerate(grow):
    if len(grow) < 5:
        grow.append(x + 10)
    seen.append(x)
assert seen == [1, 2, 11, 12, 21]

# the second source of a zip directly in the comprehension is read live too
a = [1, 2, 3]
b = [10, 20, 30]


def bump(i, y):
    if i + 1 < len(b):
        b[i + 1] += 100
    return y


assert [bump(i, y) for i, y in zip(range(3), b)] == [10, 120, 130]

# the same results as before for the plain shapes
a = [1, 2, 3]
b = [10, 20, 30]
c = [7, 8, 9]
assert [x + y for x, y in zip(a, b)] == [11, 22, 33]
assert [x + y for x, y in zip(a, b) if x > 1] == [22, 33]
assert [x + y for x, y in zip(a, b) if x > 1 if y < 30] == [22]
assert {x: y for x, y in zip(a, b)} == {1: 10, 2: 20, 3: 30}
assert {x for x, y in zip(a, b)} == {1, 2, 3}
assert [list(p) for p in zip(a, b)] == [[1, 10], [2, 20], [3, 30]]
assert [list(p) for p in enumerate(a)] == [[0, 1], [1, 2], [2, 3]]
assert [x + y + z for x, y, z in zip(a, b, c)] == [18, 30, 42]
assert [i * x for i, x in enumerate(a, 5)] == [5, 12, 21]
assert [i * x for i, x in enumerate(a, start=3)] == [3, 8, 15]
assert [i for i, _ in enumerate(a)] == [0, 1, 2]
assert [x for _, x in zip(a, b)] == [10, 20, 30]
assert [i + x * y for i, (x, y) in enumerate(zip(a, b))] == [10, 41, 92]
assert [x for x, y in zip(a, b) for z in range(2)] == [1, 1, 2, 2, 3, 3]
assert [[x * y for y in b] for x, _ in zip(a, c)] == [[10, 20, 30], [20, 40, 60], [30, 60, 90]]
assert sum(x * y for x, y in zip(a, b)) == 140
assert max(i for i, x in enumerate(a) if x < 3) == 1
assert list(x + y for x, y in zip(a, b)) == [11, 22, 33]
assert [1 for x in zip([], [])] == []
assert len([x for x in zip(a, b)]) == 3
assert len([x for x in enumerate(a)]) == 3
assert [list(p) for p in zip(a, b)][1] == [2, 20]

# the shortest source ends it, a string and a range are sources too
assert [(x, y) == (x, y) for x, y in zip([1, 2, 3], [4, 5])] == [True, True]
assert [c for c in "ab"] == ["a", "b"]
assert [x for x, y in zip(range(5), range(3))] == [0, 1, 2]
assert [i for i, ch in enumerate("abc")] == [0, 1, 2]

# not the builtin: a name of the script's own
def zip2(p, q):
    return [[p[0], q[0]]]


assert [x + y for x, y in zip2(a, b)] == [11]

# a function with the comprehension inside, called many times
def pairs_sum(xs, ys):
    return [x + y for x, y in zip(xs, ys)]


total = 0
for n in range(50):
    total += sum(pairs_sum([n, 1], [2, 3]))
assert total == sum(n + 2 + 4 for n in range(50))


def many():
    r = []
    for n in range(3):
        r.append([x + y for x, y in zip([n], [n])])
        r.append({i: x for i, x in enumerate([n])})
        r.append([i for i, x in enumerate([n, n])])
        r.append(sum(i + x for i, x in enumerate([n, n, n])))
    return r


assert many() == [[0], {0: 0}, [0, 1], 3, [2], {0: 1}, [0, 1], 6, [4], {0: 2}, [0, 1], 9]
print("ok")
