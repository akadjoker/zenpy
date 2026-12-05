# `t += (x,)` makes a new tuple: other names of t keep the old one, and a tuple
# default stays empty. `xs += ys` on a list still extends in place.

def collect(x, acc=()):
    acc += (x,)
    return list(acc)

print(collect(1), collect(2))

# global
BASE = ("a",)
names = BASE
names += ("b",)
print(list(BASE), list(names))
names += ("c", "d")
print(list(BASE), list(names))

# local
def local():
    a = (1, 2)
    b = a
    b += (3,)
    b += ((4, 5), (6, 7))
    return [list(a), len(b), b[2], list(b[3])]

print(local())

# upvalue
def outer():
    t = (1,)
    keep = t
    def inner():
        nonlocal t
        t += (2,)
    inner()
    return [list(keep), list(t)]

print(outer())

# self.field, obj.field and obj[key]
class Box:
    def __init__(self):
        self.t = (1,)
    def grow(self):
        old = self.t
        self.t += (2,)
        return [list(old), list(self.t)]

box = Box()
print(box.grow())
old = box.t
box.t += (3,)
print(list(old), list(box.t))

d = {"k": (1,)}
old = d["k"]
d["k"] += (2,)
print(list(old), list(d["k"]))

def nested():
    grid = [[(0,)]]
    old = grid[0][0]
    grid[0][0] += (1,)
    return [list(old), list(grid[0][0])]

print(nested())

# a parenthesized tuple in parentheses, and a tuple of one built from a call
t = (1,)
keep = t
t += ((len(keep),))
print(list(keep), list(t))

# lists: every name sees the extension
xs = [1]
alias = xs
xs += [2]
ys = [3, 4]
xs += ys
xs += list((5,))
xs += ()
print(xs, alias)

def grow_list():
    xs = [1]
    alias = xs
    xs += (ys)
    xs += [(9, 9)]
    return [alias[0], len(alias), alias[2]]

print(grow_list())

# a tuple inside the right side does not make it a tuple literal
words = []
same = words
words += sorted((2, 1))
words += [x for x in (3, 4)]
print(same)
