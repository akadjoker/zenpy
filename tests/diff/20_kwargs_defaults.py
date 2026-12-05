# keyword and default arguments, classes with methods that share a name (bug 8)
import dmod_a
def f(a, b=2, c=3): return a * 100 + b * 10 + c
print(f(1), f(1, 5), f(1, c=7), f(a=4, c=6, b=5), f(b=9, a=8))
def g(a, *args, **kw): return [a, list(args), sorted(kw.items()) == [("x", 1), ("y", 2)]]
print(g(0, 1, 2, x=1, y=2))
print(g(a=5, x=1, y=2))
def h(*args, **kw): return len(args) * 10 + len(kw)
print(h(), h(1, 2), h(x=1), h(1, y=2, z=3))
print(h(*[1, 2, 3]), h(**{"a": 1}), h(*[1], 2, **{"b": 3}, c=4))
print(f(*[1, 2]), f(**{"a": 1, "c": 9}), f(1, **{"b": 8}))
def acc(x, into=[]):
    into.append(x)
    return len(into)
print(acc(1), acc(2), acc(3, []), acc(4))
K = 10
def d(x=K * 2): return x
K = 99
print(d(), d(1), K)
class Pen:
    def line(self, x0, y0, x1, y1, z=0, width=1): return "Pen width %d z %d" % (width, z)
    def area(self, h=3, w=4): return w * 100 + h
class Fig:
    def line(self, x0, y0, x1, y1, width=1, z=0): return "Fig width %d z %d" % (width, z)
    def area(self, w=5, h=6): return w * 100 + h
print(Pen().line(1, 2, 3, 4, z=7))
print(Fig().line(1, 2, 3, 4, z=7))
print(dmod_a.Fig().line(1, 2, 3, 4, z=7))
print(dmod_a.Fig().area(h=9), Pen().area(w=9), Fig().area(h=1, w=2))
print(dmod_a.line(1, c=9), dmod_a.line(c=1, a=2))
objs = [Pen(), Fig(), dmod_a.Fig()]
for o in objs: print(o.area(w=1), o.area(h=1), o.area(1, h=2))
class Holder:
    def __init__(self):
        self.p = Pen()
        self.f = dmod_a.Fig()
    def go(self):
        return self.p.area(h=7) * 10000 + self.f.area(h=8)
print(Holder().go())
def line(a, b=1, c=2): return a * 100 + b * 10 + c
print(line(1, c=5), Pen().line(0, 0, 0, 0, width=3))
def via(obj): return obj.area(w=3, h=4)
print(via(Pen()), via(Fig()), via(dmod_a.Fig()))
class Base:
    def __init__(self, a, b=2, c=3):
        self.v = a * 100 + b * 10 + c
class Child(Base):
    def __init__(self, a, c=7):
        super().__init__(a, c=c)
print(Base(1).v, Base(1, c=9).v, Child(2).v, Child(2, c=1).v, Child(c=4, a=3).v)
cls = Child
print(cls(5, c=0).v)
m = Pen().area
print(m(w=2), m(2, 3))
l2 = lambda a, b=4: a * 10 + b
print(l2(1), l2(1, 2), l2(b=3, a=5))
def kwonly(a, *, b=1, c=2): return a * 100 + b * 10 + c
print(kwonly(1), kwonly(1, c=5), kwonly(1, b=7, c=8))
def many(a, b, c, d, e, f=6, g=7, h=8): return [a, b, c, d, e, f, g, h]
print(many(1, 2, 3, 4, 5, h=80), many(e=5, d=4, c=3, b=2, a=1, g=70))
def order(v):
    print("eval", v)
    return v
print(f(c=order(1), a=order(2), b=order(3)))
try:
    f(1, z=2)
except TypeError as e:
    print(e)
try:
    f()
except TypeError as e:
    print(e)
try:
    f(1, a=2)
except TypeError as e:
    print(e)
try:
    f(1, 2, 3, 4)
except TypeError as e:
    print(e)
try:
    dmod_a.Fig().line(1, 2, 3, 4, q=1)
except TypeError as e:
    print("TypeError")
try:
    Pen().area(1, 2, 3)
except TypeError as e:
    print("TypeError")
def outer(a, b=1):
    def inner(c, d=b): return c * 10 + d
    return inner(a)
print(outer(2), outer(2, 5))
def rec(n, acc=0):
    return acc if n == 0 else rec(n - 1, acc=acc + n)
print(rec(10))
print("a", "b", sep="-", end="!\n")
print(*[1, 2, 3], sep="")
class Kw:
    def __init__(self, **kw): self.kw = kw
    def get(self, k, default=None): return self.kw.get(k, default)
print(Kw(a=1).get("a"), Kw().get("a", default=5), Kw(default=2).get("default"))
