# J40 step 8c: math.sqrt runs as one instruction in compiled code while the module still holds the native.
import math


def roots(n):
    t = 0.0
    for i in range(n):
        x = i * 0.25
        t = t + math.sqrt(x) + math.sqrt(i) + math.sqrt(i % 3 == 0)
    return t


class V:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def length(self):
        return math.sqrt(self.x * self.x + self.y * self.y)


def lengths(n):
    t = 0.0
    for i in range(n):
        v = V(i * 0.5, 3)
        t = t + v.length()
    return t


print(roots(3000))
print(lengths(2000))
print(roots(50))
