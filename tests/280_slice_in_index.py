# m[:, 1:]: an index of several parts, slices among them, as numpy's users write it


class Grid:
    def __init__(self, rows):
        self.rows = rows

    def __getitem__(self, key):
        return key

    def __setitem__(self, key, value):
        self.rows.append((key, value))

    def __delitem__(self, key):
        self.rows.append(("del", key))


g = Grid([])
n = 2
assert g[:, 1:] == (slice(None), slice(1, None))
assert g[:, n:] == (slice(None), slice(2, None))
assert g[0, ::2] == (0, slice(None, None, 2))
assert g[1:2, 3:4:5, 6] == (slice(1, 2), slice(3, 4, 5), 6)
assert g[n:n + 1, n] == (slice(2, 3), 2)
assert g[n + 1:, "x"] == (slice(3, None), "x")
assert g[::, :] == (slice(None), slice(None))
assert g[:, ] == (slice(None),)
assert g[(1, 2)[0]:(3, 4)[1], 0] == (slice(1, 4), 0)
assert g[(lambda a, b: a)(1, 2):] == slice(1, None)
g[:, 0] = 5
g[1:, n] = 6
del g[:, 1]
assert g.rows == [((slice(None), 0), 5), ((slice(1, None), 2), 6), ("del", (slice(None), 1))]


def inside(m, k):
    row, column = k, k + 1
    part = m[row:column, column:]
    return part, row, column


assert inside(g, 4) == ((slice(4, 5), slice(5, None)), 4, 5)
xs = list(range(10))
assert xs[(1, 2)[0]:5] == [1, 2, 3, 4]
assert xs[max(1, 2):max(3, 4)] == [2, 3]
print("ok")
