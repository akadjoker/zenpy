x, y = 4, 4
assert (x, y) in ((4, 4), (5, 4))
assert (x, y + 1) not in ((4, 4), (5, 4))
assert [1, 2] in [[0], [1, 2]]
assert [[1], 2] in [[[1], 2]]
assert {"a": 1} in [{"a": 1}]
assert [1, 2] not in [[2, 1]]
assert 1 in [1.0] and 2.0 in [2]
pts = [(i, i * 2) for i in range(5)]
assert pts.index((3, 6)) == 3
assert (1, 1) in set([(1, 1)])
print("ok")
