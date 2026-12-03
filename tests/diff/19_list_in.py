x, y = 4, 4
print((x, y) in ((4, 4), (5, 4)), (x, y + 1) in ((4, 4), (5, 4)))
print([1, 2] in [[0], [1, 2]], [[1], 2] in [[[1], 2]], [1, 2] in [[2, 1]])
print({"a": 1} in [{"a": 1}], 1 in [1.0], 2.0 in [2])
pts = [(i, i * 2) for i in range(5)]
print(pts.index((3, 6)), (3, 6) in pts, (3, 7) in pts)
