a = {1, 2, 3}
b = a
b |= {9}
print(sorted(a), sorted(b), b is a)
b &= {1, 9}
print(sorted(a))
b -= {1}
print(sorted(a))
b ^= {9, 5}
print(sorted(a))

def merge(dst, src):
    dst |= src
    dst -= {0}

seen = {0, 1}
merge(seen, {2, 3})
print(sorted(seen))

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
print(sorted(al), box.s is al, sorted(box.t[0]))

g = {1}
h = g
def bump():
    global g
    g |= {4}
bump()
print(sorted(h), g is h)

def outer():
    n = {1}
    m = n
    def inner():
        nonlocal n
        n ^= {1, 2}
    inner()
    return m, n
m, n = outer()
print(sorted(m), n is m)

x = 6
x |= 1
x &= 5
x ^= 3
x -= 1
print(x)
flags = 0
for i in range(4):
    flags |= 1 << i
flags &= ~2
print(flags)
