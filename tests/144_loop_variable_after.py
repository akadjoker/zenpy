# The loop variable keeps its last value after the loop, as in Python.
def last_index(items, target):
    for i in range(len(items)):
        if items[i] == target:
            break
    return i

def last_item(items):
    for item in items:
        pass
    return item

def keeps_old(items):
    k = "old"
    for k in items:
        pass
    return k

def empty_keeps(n):
    j = 99
    for j in range(n):
        pass
    return j

def in_handler(items):
    try:
        for x in range(5):
            if x == 3:
                raise ValueError("stop")
    except ValueError:
        return x

def in_handler_items(items):
    try:
        for e in items:
            if e == "bad":
                raise ValueError("stop")
    except ValueError:
        return e

def nested(rows):
    for r in range(2):
        for c in range(3):
            pass
    return r, c

def parameter(n):
    for n in range(4):
        pass
    return n

def comprehension_does_not_leak():
    squares = [q * q for q in range(3)]
    return squares

print(last_index([5, 6, 7], 6), last_index([5, 6, 7], 7), last_index([5, 6, 7], 9))
print(last_item(["a", "b", "c"]), keeps_old([1, 2, 3]), keeps_old([]), empty_keeps(0), empty_keeps(3))
print(in_handler([]), in_handler_items(["a", "bad", "c"]))
print(list(nested([])), parameter(0), parameter(3), comprehension_does_not_leak())

for tile in ["floor", "wall"]:
    pass
print(tile)
for step in range(4):
    if step == 2:
        break
print(step)
step = 7
for step in range(0):
    pass
print(step)
try:
    for n in range(3):
        raise ValueError("x")
except ValueError:
    print("n", n)

total = 0
for idx in range(5):
    total += idx
print(total, idx)

class Grid:
    def find(self, cells, value):
        for pos in range(len(cells)):
            if cells[pos] == value:
                break
        return pos
print(Grid().find([1, 2, 3], 2))
