import math

class Vec:
    def __init__(self, x, y):
        self.x = x
        self.y = y

class PowerUp:
    duration = 12.0
    tint = Vec(1.0, 0.82)
    scale = 2 * 3 + 1
    half = -1.5 * 2
    names = ["a", "b"]
    root = math.sqrt(16)
    label = "up" + "grade"
    state = "idle"
    after = 7

    def __init__(self):
        self.t = 0.0

    def info(self):
        return [self.duration, self.tint.x, self.scale, self.half, self.names, self.root, self.label, self.state, self.after]

p = PowerUp()
q = PowerUp()
print(p.info())
print(q.tint is p.tint, q.names is p.names)
p.scale = 1
print(p.scale, q.scale, PowerUp().scale)

def make():
    class Local:
        k = 3 * 3
        m = [1, 2, 3]
    return Local()

print(make().k, make().m)
