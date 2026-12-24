# J62 A10, C: zip steps its arguments in turn, map takes several, filter(None) keeps the true items, any and all stop
# at the item that decides.
def endless():
    n = 0
    while True:
        yield n
        n += 1


it = iter([1, 2, 3, 4, 5, 6, 7])
assert [list(p) for p in list(zip(it, it))] == [[1, 2], [3, 4], [5, 6]]
assert [list(p) for p in list(zip("ab", endless()))] == [["a", 0], ["b", 1]]
g = endless()
pairs = zip(range(2), g)
assert [list(p) for p in pairs] == [[0, 0], [1, 1]]
assert next(g) == 2
assert list(zip()) == []
assert [list(p) for p in list(zip([1, 2]))] == [[1], [2]]
assert [list(p) for p in list(enumerate("ab", 5))] == [[5, "a"], [6, "b"]]
assert [list(p) for p in list(enumerate("ab", start=1))] == [[1, "a"], [2, "b"]]

assert list(map(lambda a, b: a * b, [1, 2, 3], [4, 5])) == [4, 10]
assert list(map(max, [1, 9], [5, 5], [3, 3])) == [5, 9]
assert list(map(pow, [2, 3], [3, 2])) == [8, 9]
assert list(filter(None, [0, 1, "", "a", None, [], [0]])) == [1, "a", [0]]
assert list(filter(lambda v: v % 2, range(6))) == [1, 3, 5]

assert any(n > 3 for n in [1, 5])
assert any(endless())
assert not all(endless())
assert all([]) and not any([])
assert all([1, "a"]) and not all([1, ""])


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


print(message(lambda: list(zip([1, 2], [1], strict=True))))
print(message(lambda: list(zip([1], [1, 2], strict=True))))
print(message(lambda: list(zip([1], [1], [1, 2], strict=True))))
print(message(lambda: list(zip([1, 2], [1, 2], [1], strict=True))))
print(message(lambda: map(abs)))
print(message(lambda: list(enumerate("ab", "c"))))
print(message(lambda: list(map(lambda a: a / 0, [1]))))
print(len(list(zip([1, 2], [3, 4], strict=True))))


# collect() inside the function of a map, a filter or a sorted: what they hold stays alive
def grow(i):
    s = "item" + str(i)
    try:
        collect()
    except NameError:
        pass
    return [s] * 3


rows = list(map(grow, range(40)))
assert [r[0] for r in rows] == ["item" + str(i) for i in range(40)]
assert len(list(filter(grow, ["k" + str(i) for i in range(20)]))) == 20
assert sorted([str(i) for i in range(20)], key=lambda s: grow(s)[0])[1] == "1"
print("ok")
