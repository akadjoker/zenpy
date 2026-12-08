# expect: cannot assign 'Enemy.speed': a class variable is the starting value
# type(self).speed *= 2: a runtime error.
class Enemy:
    speed = 1
    def faster(self):
        type(self).speed *= 2
Enemy().faster()
