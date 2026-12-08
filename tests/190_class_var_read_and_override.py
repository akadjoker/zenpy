# Class variables can still be read through the class and redefined by a subclass; an instance keeps its own copy.
# (Writing one through the class is refused: tests/errors/class_var_*.py.)
class Enemy:
    speed = 1
    def __init__(self):
        self.speed = self.speed * 2

class Boss(Enemy):
    speed = 10

class Minion(Enemy):
    pass

e = Enemy()
e.speed = 7
assert Enemy.speed == 1
assert Boss.speed == 10
assert Minion.speed == 1
assert e.speed == 7
assert Boss().speed == 20
assert Minion().speed == 2
assert Enemy().speed == 2
k = Boss
assert k.speed == 10
assert getattr(Boss, "speed") == 10
print("ok")
