# A shared setting kept in a module variable (the way to do what `Enemy.speed = 2` would do in Python).
# Common subset: the same output under CPython and zen.
DIFFICULTY = 1.0
SETTINGS = {"spawn_every": 3, "damage": 2}

class Enemy:
    base_speed = 2.0

    def __init__(self, name):
        self.name = name
        self.x = 0.0

    def speed(self):
        return self.base_speed * DIFFICULTY

    def step(self):
        self.x += self.speed()

class Fast(Enemy):
    base_speed = 3.5

def set_difficulty(level):
    global DIFFICULTY
    DIFFICULTY = 1.0 + 0.5 * level
    SETTINGS["damage"] = 2 + level

enemies = [Enemy("a"), Fast("b")]
log = []
for frame in range(1, 10):
    if frame == 4:
        set_difficulty(2)       # every enemy, old and new, sees it
    if frame % SETTINGS["spawn_every"] == 0:
        enemies.append(Fast("f%d" % frame) if frame % 2 else Enemy("e%d" % frame))
    for en in enemies:
        en.step()
    log.append("%d %s" % (frame, " ".join("%s=%.2f" % (en.name, en.x) for en in enemies)))

for line in log:
    print(line)
print("damage", SETTINGS["damage"], "difficulty", DIFFICULTY)
assert enemies[0].x == 2.0 * 3 + 4.0 * 6
