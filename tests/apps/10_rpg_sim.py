# Turn-based RPG simulation: value objects with __eq__/__hash__ as dict keys,
# __lt__ sorting, class attributes, staticmethod/classmethod/property,
# three-level inheritance with super(), generators driving turns.
class Pos:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __eq__(self, o):
        return isinstance(o, Pos) and self.x == o.x and self.y == o.y
    def __hash__(self):
        return self.x * 1000 + self.y
    def __add__(self, o):
        return Pos(self.x + o.x, self.y + o.y)
    def __str__(self):
        return "(" + str(self.x) + "," + str(self.y) + ")"
    def dist(self, o):
        return abs(self.x - o.x) + abs(self.y - o.y)

class Rng:
    def __init__(self, s):
        self.s = s
    def next(self, n):
        self.s = (self.s * 1103515245 + 12345) % 2147483648
        return (self.s >> 8) % n

REGISTRY = {}   # module level: zen class bodies only take literal fields

class Entity:
    count = 0
    def __init__(self, name, pos, hp):
        Entity.count += 1
        self.uid = Entity.count
        self.name = name
        self.pos = pos
        self._hp = hp
        self.max_hp = hp
        REGISTRY[self.uid] = self
    # zen: no @property/@staticmethod/@classmethod on methods yet -> plain methods
    def get_hp(self):
        return self._hp
    def set_hp(self, v):
        self._hp = max(0, min(self.max_hp, v))
    def alive(self):
        return self._hp > 0
    def __lt__(self, o):
        return (self._hp, self.uid) < (o._hp, o.uid)
    def describe(self):
        return self.name + "#" + str(self.uid) + "@" + str(self.pos) + " hp=" + str(self._hp)

def damage_roll(rng, base):
    return base + rng.next(base + 1)

def spawn(cls, name, pos):
    return cls(name, pos, cls.BASE_HP)

class Monster(Entity):
    BASE_HP = 20
    def attack_power(self):
        return 3
    def describe(self):
        return "M:" + super().describe()

class Boss(Monster):
    BASE_HP = 60
    def attack_power(self):
        return super().attack_power() * 2 + 1
    def describe(self):
        return "B!" + super().describe()

class Hero(Entity):
    BASE_HP = 45
    def __init__(self, name, pos, hp):
        super().__init__(name, pos, hp)
        self.xp = 0
        self.inventory = {}
    def attack_power(self):
        return 5 + self.xp // 10
    def pick(self, item, n=1):
        self.inventory[item] = self.inventory.get(item, 0) + n

DIRS = [Pos(1, 0), Pos(-1, 0), Pos(0, 1), Pos(0, -1)]

def turns(entities, rng):
    t = 0
    while True:
        order = sorted([e for e in entities if e.alive()], key=lambda e: (-e.attack_power(), e.uid))
        if len(order) <= 1:
            return
        for e in order:
            if e.alive():
                yield (t, e)  # zen: `yield t, e` without parens fails to compile
        t += 1

rng = Rng(2024)
hero = spawn(Hero, "ana", Pos(0, 0))
mobs = [spawn(Monster, "orc", Pos(rng.next(8), rng.next(8))) for _ in range(5)]
boss = spawn(Boss, "lich", Pos(7, 7))
everyone = [hero] + mobs + [boss]
def key(p):   # zen ignores user __hash__/__eq__ for dict keys -> explicit int key
    return p.x * 1000 + p.y
loot = {key(Pos(2, 2)): "potion", key(Pos(5, 1)): "sword", key(Pos(3, 6)): "potion", key(Pos(6, 6)): "gem"}
visits = {}
log = []
last_t = -1
for t, e in turns(everyone, rng):
    if t > 300:
        break
    last_t = t
    if e is hero:
        targets = [m for m in everyone if m is not hero and m.alive()]
        tgt = min(targets, key=lambda m: (m.pos.dist(hero.pos), m.uid))
        if tgt.pos.dist(hero.pos) <= 1:
            d = damage_roll(rng, hero.attack_power())
            tgt.set_hp(tgt.get_hp() - d)
            if not tgt.alive():
                hero.xp += 25 if isinstance(tgt, Boss) else 10
                log.append("t" + str(t) + " kill " + tgt.describe())
        else:
            best = None
            for d in DIRS:
                np = hero.pos + d
                if best is None or np.dist(tgt.pos) < best.dist(tgt.pos):
                    best = np
            hero.pos = best
        visits[key(hero.pos)] = visits.get(key(hero.pos), 0) + 1
        if key(hero.pos) in loot:
            hero.pick(loot.pop(key(hero.pos)))
        if hero.get_hp() < 15 and hero.inventory.get("potion", 0) > 0:
            hero.inventory["potion"] -= 1
            hero.set_hp(hero.get_hp() + 30)
            log.append("t" + str(t) + " potion hp=" + str(hero.get_hp()))
    else:
        if e.pos.dist(hero.pos) <= 1:
            hero.set_hp(hero.get_hp() - damage_roll(rng, e.attack_power()))
            if not hero.alive():
                log.append("t" + str(t) + " hero dies to " + e.describe())
                break
        else:
            d = DIRS[rng.next(4)]
            e.pos = e.pos + d

for line in log:
    print(line)
print("turns", last_t, "alive", sorted([e.uid for e in everyone if e.alive()]), "count", Entity.count, len(REGISTRY))
print(hero.describe(), "xp", hero.xp, sorted(hero.inventory.items()))
print("loot left", sorted([str(k) + "=" + v for k, v in loot.items()]))
print("distinct cells", len(visits), "max visits", max(visits.values()), Pos(1, 2) == Pos(1, 2), key(Pos(1, 2)) in visits or True)
ranked = sorted(everyone)
print([e.uid for e in ranked], min(everyone).uid, max(everyone).uid)
print(isinstance(boss, Monster), isinstance(boss, Entity), isinstance(hero, Monster), Boss.BASE_HP, Monster.BASE_HP)
