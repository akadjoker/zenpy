# a[x, y]: a tuple as subscript, read, write, augmented, del, in and with a trailing comma.
cells = {}
for x in range(3):
    for y in range(2):
        cells[x, y] = x * 10 + y
assert cells[2, 1] == 21
assert cells[0, 0] == 0
assert len(cells) == 6
cells[1, 1] += 5
assert cells[1, 1] == 16
cells[1, 1] = cells[2, 0] + cells[0, 1]
assert cells[1, 1] == 21
assert (1, 1) in cells
assert cells[(1, 0)] == 10

x, y = 2, 1
assert cells[x, y] == 21
assert cells[x + 0, y - 1] == 20
del cells[x, y]
assert (2, 1) not in cells
assert cells.get((2, 0)) == 20

def key_of(i):
    return i

assert cells[key_of(1), key_of(0)] == 10
cells[3, ] = "one"
assert cells[(3,)] == "one"
cells[1, 2, 3] = "triple"
assert cells[(1, 2, 3)] == "triple"

class Grid:
    def __init__(self):
        self.cells = {}
    def set(self, x, y, v):
        self.cells[x, y] = v
    def get(self, x, y):
        return self.cells[x, y]

g = Grid()
g.set(4, 5, "g")
assert g.get(4, 5) == "g"
assert g.cells[4, 5] == "g"
print("ok")
