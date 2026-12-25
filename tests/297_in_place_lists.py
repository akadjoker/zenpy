# xs *= n and xs += iterable change the list itself; __post_init__ of a base
from dataclasses import dataclass, InitVar

a = b = [1, 2]
a *= 3
print(a, b, a is b)
a *= 0
print(a, b)
a += [5]
a *= 1
a *= True
print(b)
t = u = (1, 2)
t *= 2
print(t, u)
n = 3
n *= [1]
print(n)
d = {"k": [1]}
d["k"] *= 2
print(d)

xs = ys = [0]
xs += {"a": 1, "b": 2}
xs += range(2)
xs += (c for c in "xy")
xs += {7}
xs += (1, 2)
xs += "z"
print(xs, ys is xs)
for bad in (5, None):
    try:
        xs += bad
    except TypeError as e:
        print(e)


class Items:
    def __iter__(self):
        yield from [8, 9]


def local():
    zs = [1]
    zs += Items()
    zs *= 2
    return zs


print(local())


class Base:
    def __post_init__(self):
        self.seen = "base"


@dataclass
class A(Base):
    x: int


@dataclass
class B:
    y: int

    def __post_init__(self):
        self.y += 100


class Between(B):
    pass


@dataclass
class C(Between):
    z: int = 0


@dataclass
class D(B):
    scale: InitVar[int] = 2

    def __post_init__(self, scale):
        self.y *= scale


print(A(1).seen, C(1, 2), D(3))
