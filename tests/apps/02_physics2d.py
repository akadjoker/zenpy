# 2D rigid-ish particle physics: vector class with operator overloading, collisions, spatial grid.
class Vec:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __add__(self, o):
        return Vec(self.x + o.x, self.y + o.y)
    def __sub__(self, o):
        return Vec(self.x - o.x, self.y - o.y)
    def __mul__(self, k):
        return Vec(self.x * k, self.y * k)
    def __eq__(self, o):
        return self.x == o.x and self.y == o.y
    def dot(self, o):
        return self.x * o.x + self.y * o.y
    def len2(self):
        return self.dot(self)

class Body:
    def __init__(self, id, pos, vel, r, m):
        self.id = id
        self.pos = pos
        self.vel = vel
        self.r = r
        self.m = m
        self.hits = 0

class Rng:
    def __init__(self, seed):
        self.s = seed
    def next(self):
        self.s = (self.s * 1103515245 + 12345) % 2147483648
        return self.s
    def range(self, lo, hi):
        return lo + self.next() % (hi - lo)

W = 400
H = 300
CELL = 40

def build_grid(bodies):
    grid = {}
    for b in bodies:
        key = (int(b.pos.x) // CELL, int(b.pos.y) // CELL)
        if key not in grid:
            grid[key] = []
        grid[key].append(b)
    return grid

def collide(a, b):
    d = b.pos - a.pos
    dist2 = d.len2()
    rr = a.r + b.r
    if dist2 == 0 or dist2 >= rr * rr:
        return False
    rv = b.vel - a.vel
    vn = rv.dot(d)
    if vn > 0:
        return False
    j = -2.0 * vn / (dist2 * (1.0 / a.m + 1.0 / b.m))
    a.vel = a.vel - d * (j / a.m)
    b.vel = b.vel + d * (j / b.m)
    a.hits += 1
    b.hits += 1
    return True

def step(bodies, dt):
    for b in bodies:
        b.vel = b.vel + Vec(0, 9.8) * dt
        b.pos = b.pos + b.vel * dt
        if b.pos.x < b.r:
            b.pos.x = b.r
            b.vel.x = -b.vel.x * 0.9
        if b.pos.x > W - b.r:
            b.pos.x = W - b.r
            b.vel.x = -b.vel.x * 0.9
        if b.pos.y < b.r:
            b.pos.y = b.r
            b.vel.y = -b.vel.y * 0.9
        if b.pos.y > H - b.r:
            b.pos.y = H - b.r
            b.vel.y = -b.vel.y * 0.9
    grid = build_grid(bodies)
    n = 0
    for key in grid:
        cx, cy = key
        cell = grid[key]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                other = grid.get((cx + dx, cy + dy))
                if other is None:
                    continue
                for a in cell:
                    for b in other:
                        if a.id < b.id and collide(a, b):
                            n += 1
    return n

rng = Rng(42)
bodies = []
for i in range(120):
    p = Vec(rng.range(10, W - 10), rng.range(10, H - 10))
    v = Vec(rng.range(-50, 50), rng.range(-50, 50))
    bodies.append(Body(i, p, v, rng.range(3, 9), rng.range(1, 5)))

total = 0
for frame in range(200):
    c = step(bodies, 0.016)
    total += c
    if frame % 40 == 0:
        e = 0.0
        for b in bodies:
            e += 0.5 * b.m * b.vel.len2()
        print("frame", frame, "collisions", c, "energy", round(e, 2))

print("total collisions", total)
top = sorted(bodies, key=lambda b: (-b.hits, b.id))[:5]
print([(b.id, b.hits) for b in top])
cx = sum([b.pos.x * b.m for b in bodies]) / sum([b.m for b in bodies])
print("center x", round(cx, 3), Vec(1, 2) == Vec(1, 2), Vec(1, 2) == Vec(2, 1))
