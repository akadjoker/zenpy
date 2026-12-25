# class variables written in every form of assignment, seen by the instances that already exist
class C:
    x = 1
    y = 1
    z = 1
    w = 1
    u = 1
    v = 1

    def read(self):
        return (self.x, self.y, self.z, self.w, self.u, self.v)


c = C()
C.x, C.y = 5, 6
print(c.read())
C.z: int = 7
print(c.read())
for C.w in range(3):
    pass
print(c.read())
K = C
K.u = 9
print(c.read(), C.u)


class cm:
    def __enter__(self):
        return "entered"

    def __exit__(self, *a):
        return False


with cm() as C.v:
    pass
print(c.read())
[C.x, *C.y] = 1, 2, 3
print(c.read())


class A:
    def __init__(self):
        self._x = 1

    @property
    def x(self):
        return self._x


class B(A):
    @A.x.setter
    def x(self, v):
        self._x = v * 2


b = B()
b.x = 4
print(b.x)


class Q:
    xs = [i * 2 for i in range(3)]
    if len(xs) == 3:
        big = True
    for k in xs:
        last = k


print(Q.xs, Q.big, Q.last)
