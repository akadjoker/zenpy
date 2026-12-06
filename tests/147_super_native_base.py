# super().__init__(...) and super().method() in a class that inherits from a native class,
# and super().__init__() in a class whose base has no __init__.
from random import Random

class Dice(Random):
    def __init__(self, seed, sides):
        super().__init__(seed)
        self.sides = sides
        self.rolls = 0

    def roll(self):
        self.rolls += 1
        return int(super().random() * self.sides) + 1

a = Dice(5, 6)
b = Dice(5, 6)
ra = [a.roll() for i in range(20)]
rb = [b.roll() for i in range(20)]
assert ra == rb
assert all(1 <= v <= 6 for v in ra)
assert a.rolls == 20

class Shape:
    pass

class Circle(Shape):
    def __init__(self, r):
        super().__init__()
        self.r = r

class Unit(Circle):
    def __init__(self):
        super().__init__(1)
        self.tag = "unit"

u = Unit()
assert u.r == 1 and u.tag == "unit"

class Noisy(Random):
    def __init__(self):
        self.made = True

n = Noisy()
assert n.made and 0 <= n.random() < 1

try:
    class Bad(Shape):
        def __init__(self):
            super().__init__(1)
    Bad()
    assert False
except TypeError:
    pass
print("ok")
