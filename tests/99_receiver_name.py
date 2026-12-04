# The first parameter of a method is the receiver, whatever it is called (Python's `self` is a convention).
class A:
    def __init__(s):
        s.x = 1
    def add(this, n, step=1):
        this.x += n * step
        return this.x
    def get(me):
        return me.x
    def twice(o):
        return o.add(1) + o.add(1)

a = A()
assert a.x == 1
assert a.add(2) == 3
assert a.add(2, step=5) == 13        # keyword arguments still line up behind the receiver
assert a.add(n=1, step=2) == 15
assert a.get() == 15
assert a.twice() == 16 + 17

# `self` still works, with and without an annotation on the receiver
class B:
    def __init__(self, v):
        self.v = v
    def inc(this: 'B', d):
        this.v += d
        return this
b = B(5)
assert b.inc(2).inc(3).v == 10

# a subclass whose methods call the parent's
class C(A):
    def __init__(k):
        super().__init__()
        k.y = 10
    def total(q):
        return q.x + q.y
c = C()
assert c.total() == 11

# __str__ and operators with another name
class V:
    def __init__(p, n):
        p.n = n
    def __str__(p):
        return "V" + str(p.n)
    def __add__(p, o):
        return V(p.n + o.n)
assert str(V(1) + V(2)) == "V3"
print("receiver name OK")
