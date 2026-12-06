a = {1, 2, 3}
b = a
b |= {9}
assert a == {1, 2, 3, 9} and b is a
b &= {1, 9}
assert a == {1, 9}
b -= {1}
assert a == {9}
b ^= {9, 5}
assert a == {5}

def merge(dst, src):
    dst |= src
    dst -= {0}

seen = {0, 1}
merge(seen, {2, 3})
assert seen == {1, 2, 3}

class Box:
    def __init__(self):
        self.s = {1, 2}
        self.t = [{1}, {2}]

    def grow(self):
        alias = self.s
        self.s |= {7}
        self.t[0] |= {5}
        return alias

box = Box()
al = box.grow()
assert al == {1, 2, 7} and box.s is al and box.t[0] == {1, 5}

g = {1}
h = g
def bump():
    global g
    g |= {4}
bump()
assert h == {1, 4} and g is h

def outer():
    n = {1}
    m = n
    def inner():
        nonlocal n
        n ^= {1, 2}
    inner()
    return m, n
m, n = outer()
assert m == {2} and n is m

x = 6
x |= 1
x &= 5
x ^= 3
x -= 1
assert x == 5
flags = 0
for i in range(4):
    flags |= 1 << i
flags &= ~2
assert flags == 13
