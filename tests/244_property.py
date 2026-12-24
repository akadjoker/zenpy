# J62 B1: properties, setters, decorators on methods.
class Circle:
    def __init__(self, r):
        self._r = r

    @property
    def r(self):
        return self._r

    @r.setter
    def r(self, v):
        if v < 0:
            raise ValueError("negative")
        self._r = v

    @property
    def area(self):
        return 3 * self.r ** 2


class Ball(Circle):
    @property
    def area(self):
        return 4 * super().area


c = Circle(2)
assert c.r == 2 and c.area == 12
c.r = 5
c.r += 1
assert c._r == 6 and c.area == 108
b = Ball(1)
b.r = 2
assert b.area == 48 and isinstance(b, Circle)
try:
    c.r = -1
    assert False
except ValueError as e:
    assert str(e) == "negative"
try:
    c.area = 3
    assert False
except AttributeError:
    pass
assert getattr(c, "area") == 108 and hasattr(c, "r") and not hasattr(c, "q")
total = 0
for shape in [Circle(1), Ball(1)] * 50:
    total += shape.area
assert total == 750

calls = []


def logged(fn):
    def run(self, *args, **kw):
        calls.append(len(args) + len(kw))
        return fn(self, *args, **kw)
    return run


def times(n):
    def deco(fn):
        def run(*args):
            return [fn(*args) for _ in range(n)]
        return run
    return deco


class Worker:
    def __init__(self):
        self.n = 1

    @logged
    def add(self, k, scale=1):
        self.n += k * scale
        return self.n

    @times(2)
    def get(self):
        return self.n

    @staticmethod
    @times(3)
    def fixed(v):
        return v


w = Worker()
assert w.add(2) == 3 and w.add(1, scale=4) == 7
assert w.get() == [7, 7] and Worker.fixed(1) == [1, 1, 1] and calls == [1, 2]
f = w.add
assert f(1) == 8
print("ok")
