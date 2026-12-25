# keyword-only parameters, property(...) as a call, rf"", del with a slice in the index, n.__str__()
import re


def area(w, h=2, *, scale=1, unit="m"):
    return "%d%s" % (w * h * scale, unit)


print(area(3), area(3, 4), area(3, 4, scale=2), area(3, unit="cm", h=5))


def need(a, *, key, other=[1, 2]):
    return a, key, other


print(need(1, key=2), need(a=1, key=2, other=None))
for call in (lambda: area(1, 2, 3), lambda: need(1, 2, key=3), lambda: need(1), lambda: area(1, 2, wrong=3)):
    try:
        call()
    except TypeError as e:
        print(type(e).__name__, str(e).split("(")[0])


class Door:
    def __init__(self, width, *, height=2):
        self.width = width
        self.height = height

    def open(self, *, slowly=False):
        return "slowly" if slowly else "fast"


d = Door(1, height=3)
print(d.width, d.height, d.open(), d.open(slowly=True))
for call in (lambda: Door(1, 2), lambda: d.open(True)):
    try:
        call()
        print("no error")
    except TypeError:
        print("TypeError")
f = lambda a, *, b=7: (a, b)
print(f(1), f(1, b=2))


class Box:
    def __init__(self):
        self._side = 2

    def get_side(self):
        return self._side

    def set_side(self, v):
        print("set", v)
        self._side = v

    def del_side(self):
        print("del")
        self._side = 0

    side = property(get_side, set_side, del_side, "the side")
    area = property(lambda self: self._side ** 2)
    ro = property(fget=get_side, doc="x")

    def grow(self):
        self.side += 1
        return self.side


b = Box()
b.side = 5
print(b.side, b.area, b.ro, b.grow())
del b.side
print(b.side, b.area)
try:
    b.area = 3
except AttributeError:
    print("AttributeError")

word = "cat"
print(rf"\b{word}\n", fr'{word}\d', Rf"\{word}", rF"""\t{word}""")
print(re.findall(rf"\b{word}\w*", "cat cats concat"))
print(len(rf"{word!r:>8}\\"), "a" rf"\{1 + 1}")


class Grid:
    def __delitem__(self, key):
        print(key)


g = Grid()
del g[:, 1]
del g[0, 1:2]
del g[1]

n = 42
print(n.__str__() + "!", (3.5).__repr__(), "abc".__len__(), [1, 2].__len__(), {"a": 1}.__len__(), (0).__bool__())
print((-3).__abs__(), "x".__hash__() == hash("x"), (7).__float__(), [1].__str__())
try:
    n.__nothing__()
except AttributeError as e:
    print(e)
w = 1
print(len(f"\\n"), len(f"\\n{w}\\t"), f"\x41\u00e9{w}\t|", len(f"a\\\\{w}"), f'\'{w}\"', f"a\
b{w}")
