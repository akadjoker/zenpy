# expect: cannot assign 'Enemy.speed': a class variable is the starting value
# Writing a class variable by the class name is a compile error.
class Enemy:
    speed = 1
Enemy.speed = 2
