# objects: classes, methods, inheritance, attribute access
class Body:
    def __init__(self, x, y, vx, vy):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.hits = 0

    def step(self, g):
        self.vy += g
        self.x += self.vx
        self.y += self.vy
        if self.y > 1000:
            self.y = 1000
            self.vy = -self.vy
            self.hits += 1
        if self.x < 0 or self.x > 2000:
            self.vx = -self.vx

    def energy(self):
        return self.vx * self.vx + self.vy * self.vy

class Drag(Body):
    def step(self, g):
        super().step(g)
        if self.vy > 40:
            self.vy -= 1

def run():
    bodies = []
    for i in range(1000):
        if i % 2 == 0:
            bodies.append(Body(i, i % 700, i % 13 - 6, 0))
        else:
            bodies.append(Drag(i, i % 500, i % 7 - 3, 1))
    for t in range(4000):
        for b in bodies:
            b.step(1)
    e = 0
    h = 0
    for b in bodies:
        e += b.energy()
        h += b.hits
    print(e, h)

run()
