# J62 A6 and the limit of names in a for: a comprehension target with the wrong count is a ValueError.
def bad():
    try:
        return [a for a, b in [[1, 2, 3]]]
    except ValueError as e:
        return str(e)


assert bad() == "too many values to unpack (expected 2)"
try:
    {a: b for a, b in [[1]]}
    assert False
except ValueError as e:
    assert str(e) == "not enough values to unpack (expected 2, got 1)"
assert [a + b for a, b in [[1, 2], (3, 4)]] == [3, 7]
rows = [list(range(9)), list(range(9, 18))]
total = 0
for a, b, c, d, e, f, g, h, i in rows:
    total += a * i
assert total == 153
assert [a + i for a, b, c, d, e, f, g, h, i in rows] == [8, 26]


def counter():
    n = 0

    def step():
        nonlocal n
        n += 1
        return n
    return step


step = counter()
step()
assert step() == 2
print("ok")
