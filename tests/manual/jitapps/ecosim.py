# Ecosystem on a torus grid: grass, rabbits and foxes (class hierarchy with overridden methods), a spatial
# hash in a dict, generators over neighbours, closures as policies, deaths removed during the step, births,
# A* for foxes hunting, sorted with keys, statistics per generation.
# Same output in CPython and zen. ECO_STEPS changes the length.
import os


class Rng:
    def __init__(self, seed):
        self.s = seed

    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s

    def below(self, n):
        return self.next() % n

    def chance(self, p):
        return (self.next() % 10000) < int(p * 10000)


DIRS = [[1, 0], [-1, 0], [0, 1], [0, -1]]


class World:
    def __init__(self, w, h, seed):
        self.w = w
        self.h = h
        self.rng = Rng(seed)
        self.grass = [[0] * w for _ in range(h)]
        self.rocks = {}
        self.cells = {}
        self.animals = []
        self.next_id = 1
        self.births = 0
        self.deaths = {"starved": 0, "eaten": 0, "old": 0}
        self.path_calls = 0
        self.path_nodes = 0

    def wrap(self, x, y):
        return [x % self.w, y % self.h]

    def key(self, x, y):
        return y * self.w + x

    def place(self, a):
        k = self.key(a.x, a.y)
        lst = self.cells.get(k)
        if lst is None:
            lst = []
            self.cells[k] = lst
        lst.append(a)

    def unplace(self, a):
        k = self.key(a.x, a.y)
        lst = self.cells[k]
        lst.remove(a)
        if len(lst) == 0:
            del self.cells[k]

    def at(self, x, y):
        return self.cells.get(self.key(x, y), [])

    def neighbours(self, x, y, r):
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx == 0 and dy == 0:
                    continue
                p = self.wrap(x + dx, y + dy)
                if self.key(p[0], p[1]) in self.rocks:
                    continue
                yield p

    def add(self, cls, x, y, energy):
        a = cls(self.next_id, x, y, energy)
        self.next_id += 1
        self.animals.append(a)
        self.place(a)
        return a


class Animal:
    kind = "animal"

    def __init__(self, ident, x, y, energy):
        self.id = ident
        self.x = x
        self.y = y
        self.energy = energy
        self.age = 0
        self.alive = True
        self.eaten = 0

    def max_age(self):
        return 100

    def cost(self):
        return 1

    def breed_energy(self):
        return 20

    def move_to(self, world, x, y):
        world.unplace(self)
        self.x = x
        self.y = y
        world.place(self)

    def choose(self, world):
        opts = list(world.neighbours(self.x, self.y, 1))
        return opts[world.rng.below(len(opts))]

    def eat(self, world):
        pass

    def step(self, world):
        self.age += 1
        self.energy -= self.cost()
        if self.energy <= 0:
            return "starved"
        if self.age > self.max_age():
            return "old"
        p = self.choose(world)
        if p[0] != self.x or p[1] != self.y:
            self.move_to(world, p[0], p[1])
        self.eat(world)
        if self.energy >= self.breed_energy():
            self.energy = self.energy / 2
            child = world.add(type(self), self.x, self.y, self.energy)
            child.age = 0
            world.births += 1
        return None


class Rabbit(Animal):
    kind = "rabbit"

    def max_age(self):
        return 60

    def breed_energy(self):
        return 14

    def choose(self, world):
        best = None
        best_g = -1
        for p in world.neighbours(self.x, self.y, 1):
            g = world.grass[p[1]][p[0]]
            danger = 0
            for a in world.at(p[0], p[1]):
                if a.kind == "fox":
                    danger += 1
            score = g - danger * 10
            if score > best_g:
                best_g = score
                best = p
        if best is None:
            return [self.x, self.y]
        return best

    def eat(self, world):
        g = world.grass[self.y][self.x]
        if g > 0:
            take = min(g, 3)
            world.grass[self.y][self.x] = g - take
            self.energy += take * 1.5


class Fox(Animal):
    kind = "fox"

    def max_age(self):
        return 90

    def cost(self):
        return 0.75

    def breed_energy(self):
        return 30

    def choose(self, world):
        target = None
        best_d = 999
        for p in world.neighbours(self.x, self.y, 3):
            for a in world.at(p[0], p[1]):
                if a.kind == "rabbit" and a.alive:
                    d = torus_dist(world, self.x, self.y, p[0], p[1])
                    if d < best_d or (d == best_d and a.id < target.id):
                        best_d = d
                        target = a
        if target is None:
            return Animal.choose(self, world)
        path = astar(world, self.x, self.y, target.x, target.y)
        if path is None or len(path) < 2:
            return [self.x, self.y]
        return path[1]

    def eat(self, world):
        for a in list(world.at(self.x, self.y)):
            if a.kind == "rabbit" and a.alive:
                a.alive = False
                world.deaths["eaten"] += 1
                self.energy += a.energy * 0.6 + 4
                self.eaten += 1
                return


def torus_dist(world, x0, y0, x1, y1):
    dx = abs(x0 - x1)
    dy = abs(y0 - y1)
    return min(dx, world.w - dx) + min(dy, world.h - dy)


def astar(world, sx, sy, tx, ty):
    world.path_calls += 1
    start = world.key(sx, sy)
    goal = world.key(tx, ty)
    openl = [[torus_dist(world, sx, sy, tx, ty), 0, start]]
    came = {start: -1}
    gcost = {start: 0}
    while len(openl) > 0:
        bi = 0
        for i in range(1, len(openl)):
            if openl[i][0] < openl[bi][0] or (openl[i][0] == openl[bi][0] and openl[i][2] < openl[bi][2]):
                bi = i
        cur = openl.pop(bi)
        k = cur[2]
        world.path_nodes += 1
        if k == goal:
            path = []
            while k != -1:
                path.append([k % world.w, k // world.w])
                k = came[k]
            path.reverse()
            return path
        cx = k % world.w
        cy = k // world.w
        for d in DIRS:
            p = world.wrap(cx + d[0], cy + d[1])
            nk = world.key(p[0], p[1])
            if nk in world.rocks:
                continue
            ng = gcost[k] + 1
            if nk not in gcost or ng < gcost[nk]:
                gcost[nk] = ng
                came[nk] = k
                openl.append([ng + torus_dist(world, p[0], p[1], tx, ty), ng, nk])
        if world.path_nodes > 2000000:
            return None
    return None


def grow_policy(rate, cap):
    def grow(world):
        n = 0
        for y in range(world.h):
            row = world.grass[y]
            for x in range(world.w):
                if row[x] < cap and world.rng.chance(rate):
                    row[x] += 1
                    n += 1
        return n
    return grow


def census(world):
    counts = {}
    energy = {}
    for a in world.animals:
        counts[a.kind] = counts.get(a.kind, 0) + 1
        energy[a.kind] = energy.get(a.kind, 0) + a.energy
    out = []
    for k in sorted(counts.keys()):
        out.append("%s=%d e=%.2f" % (k, counts[k], energy[k] / counts[k]))
    return " ".join(out)


def step(world, grow):
    world.rng.next()
    order = sorted(world.animals, key=lambda a: (a.kind == "fox", a.id))
    for a in order:
        if not a.alive:
            continue
        why = a.step(world)
        if why is not None:
            a.alive = False
            world.deaths[why] += 1
    dead = [a for a in world.animals if not a.alive]
    for a in dead:
        world.unplace(a)
    world.animals = [a for a in world.animals if a.alive]
    return grow(world)


def main():
    steps = int(os.getenv("ECO_STEPS") or "60")
    world = World(40, 24, 12345)
    for i in range(30):
        x = world.rng.below(world.w)
        y = world.rng.below(world.h)
        if x % 7 != 3:
            world.rocks[world.key(x, y)] = True
    for y in range(world.h):
        for x in range(world.w):
            world.grass[y][x] = world.rng.below(5)
    for i in range(60):
        world.add(Rabbit, world.rng.below(world.w), world.rng.below(world.h), 8 + world.rng.below(6))
    for i in range(8):
        world.add(Fox, world.rng.below(world.w), world.rng.below(world.h), 15 + world.rng.below(10))
    grow = grow_policy(0.08, 6)
    for t in range(steps):
        g = step(world, grow)
        if t % 10 == 0 or t == steps - 1:
            total_grass = 0
            for row in world.grass:
                total_grass += sum(row)
            print("t=%d grew=%d grass=%d %s" % (t, g, total_grass, census(world)))
    print("births", world.births, "deaths", [[k, world.deaths[k]] for k in sorted(world.deaths.keys())])
    print("paths", world.path_calls, "nodes", world.path_nodes)
    top = sorted([a for a in world.animals if a.kind == "fox"], key=lambda a: (-a.eaten, a.id))[:3]
    print("top foxes", [[a.id, a.eaten, a.age] for a in top])
    old = sorted(world.animals, key=lambda a: (-a.age, a.id))[:5]
    print("oldest", [[a.kind, a.id, a.age] for a in old])


main()
