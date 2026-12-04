# A keyword argument must reach the parameter of the function that runs, not
# the one of another class that happens to declare a method with the same
# name in the importing script.
import mod101_helper

class HeroPen:
    def line(self, x, color, z=60):
        return [x, color, z]

class Holder:
    def __init__(self):
        self.f = mod101_helper.ZzA()
    def draw(self, z):
        return self.f.line(1, 2, z=z)

assert mod101_helper.ZzA().line(1, 2, z=7) == [1, 2, 0, 1, 7]
assert Holder().draw(9) == [1, 2, 0, 1, 9]
a = mod101_helper.ZzA()
assert a.line(1, 2, width=4, z=3) == [1, 2, 0, 4, 3]
assert a.line(1, 2, 5, z=3) == [1, 2, 5, 1, 3]

# the script's own class keeps working, typed or not
p = HeroPen()
assert p.line(1, 2, z=7) == [1, 2, 7]
assert p.line(1, color=3) == [1, 3, 60]
print("ok")
