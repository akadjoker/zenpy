# `f = Cls.method; f(obj, ...)` calls the method with obj as self (bugs 147: self counted as an extra argument), and a
# method called through its class with an instance of an unrelated class as self is a TypeError (it wrote the other
# class's field slots: `A.set(b)` changed `b.b`).
class A:
    def __init__(self):
        self.a = 0
    def set(self, v):
        self.a = v
        return self
    def get(self):
        return self.a

class B:
    def __init__(self):
        self.b = 0

class C(A):
    pass

a = A()
f = A.set
assert f(a, 4) is a and a.a == 4
table = {"get": A.get, "set": A.set}
table["set"](a, 7)
assert table["get"](a) == 7
assert getattr(A, "get")(a) == 7
c = C()
A.set(c, 2)
assert C.get(c) == 2 and A.get(c) == 2 and f(c, 3).a == 3

b = B()
for call in [lambda: A.set(b, 1), lambda: f(b, 1), lambda: A.get(b)]:
    try:
        call()
        assert False
    except TypeError as e:
        assert "needs an instance of A as self, got B" in str(e), str(e)
assert b.b == 0

# a class used as a namespace of functions that take no self still works
class Util:
    def twice(x):
        return x * 2
assert Util.twice(4) == 8
g = Util.twice
assert g(5) == 10
try:
    f(a)
    assert False
except TypeError:
    pass
print("ok")
