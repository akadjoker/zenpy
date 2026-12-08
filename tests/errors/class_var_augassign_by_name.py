# expect: cannot assign 'Enemy.speed': a class variable is the starting value
# An augmented write by the class name, inside a function, is a compile error too.
class Enemy:
    speed = 1
def harder():
    Enemy.speed += 1
