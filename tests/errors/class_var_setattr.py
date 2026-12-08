# expect: cannot assign 'Enemy.speed': a class variable is the starting value
# setattr on the class: a runtime error.
class Enemy:
    speed = 1
setattr(Enemy, "speed", 3)
