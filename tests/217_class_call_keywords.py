# Bug 182: a method called through its class (`Cls.m(obj, x, c=5)`) lost its keyword arguments: c kept its
# default. Expected values from CPython.
class A:
    def __init__(self):
        self.v = 1

    def g(self, a, b, c=0, d=0):
        return [a, b, c, d]


class B(A):
    pass


x = B()
assert A.g(x, 1, 2, c=5) == [1, 2, 5, 0]
assert B.g(x, 1, 2, d=7, c=5) == [1, 2, 5, 7]
assert A.g(x, 1, b=2) == [1, 2, 0, 0]
assert x.g(1, 2, c=5) == [1, 2, 5, 0]
print("ok")
