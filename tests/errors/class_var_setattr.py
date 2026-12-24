# expect: cannot assign 'Enemy.speed': a class variable is the starting value
# setattr on the class with a name the compiler does not see: a runtime error.
class Enemy:
    speed = 1
setattr(Enemy, "sp" + "eed", 3)
