# expect: cannot assign 'Enemy.speed': a class variable is the starting value
# Through a variable that holds the class: a runtime error.
class Enemy:
    speed = 1
def bump(cls):
    cls.speed = 5
bump(Enemy)
