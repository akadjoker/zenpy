# `del obj.name` removes an instance attribute, as in CPython.
class P:
    kind = "p"
    def __init__(self):
        self.x = 1
        self.y = 2

    def getx(self):
        return self.x

    def has_x(self):
        return hasattr(self, "x")

    def drop(self):
        del self.x

    def total(self):
        return self.x + self.y

p = P()
print(p.x, p.y)
del p.x
print(hasattr(p, "x"), p.y)
for read in (lambda: p.x, lambda: getattr(p, "x")):
    try:
        read()
        print("no error")
    except AttributeError:
        print("AttributeError")
    except TypeError:
        print("TypeError")
print(p.has_x())
p.x = 5
print(p.x, p.getx(), p.total())  # self.x is back after the assignment
p.drop()
print(p.has_x())
try:
    del p.x
except AttributeError as e:
    print("AttributeError", e)
try:
    del p.never_there
except AttributeError as e:
    print("AttributeError", e)

q = P()
q.extra = 3
print(q.extra)
del q.extra
print(hasattr(q, "extra"), q.x)
other = P()
print(other.x, hasattr(other, "extra"))

q.kind = "own"
print(q.kind)
del q.kind
print(q.kind)

class Node:
    def __init__(self, nxt):
        self.nxt = nxt
        self.val = 0

a = Node(None)
b = Node(a)
del b.nxt.val
print(hasattr(a, "val"), hasattr(b, "val"))
del b.nxt
print(hasattr(b, "nxt"), hasattr(a, "val"))

xs = [1, 2, 3]
del xs[0]
d = {"k": 1, "j": 2}
del d["k"]
print(xs, d)

items = [P() for i in range(2000)]
for it in items[::2]:
    del it.y
junk = [[i] for i in range(3000)]
print(sum(1 for it in items if hasattr(it, "y")), items[1].y)
