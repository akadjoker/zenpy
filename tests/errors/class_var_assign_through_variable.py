# expect: cannot assign 'Enemy.speed': a class variable is the starting value
# Through a variable the compiler does not know to hold the class: a runtime error.
class Enemy:
    speed = 1
def bump(kind):
    kind.speed = 5
bump(Enemy)
