# Arena shooter: pooled bullets, enemy waves, pickups, a combo meter and a scoreboard.
import math
import random

ARENA = 40.0
BULLET_SPEED = 38.0


class Bullet:
    __slots__ = ("x", "z", "vx", "vz", "life", "alive", "damage", "pierce", "hits")

    def __init__(self):
        self.x = self.z = self.vx = self.vz = 0.0
        self.life = 0.0
        self.alive = False
        self.damage = 1
        self.pierce = 0
        self.hits = []

    def fire(self, x, z, angle, damage, pierce):
        self.x, self.z = x, z
        self.vx, self.vz = math.cos(angle) * BULLET_SPEED, math.sin(angle) * BULLET_SPEED
        self.life = 1.4
        self.alive = True
        self.damage = damage
        self.pierce = pierce
        self.hits.clear()


class Pool:
    def __init__(self, factory, size):
        self.items = [factory() for _ in range(size)]
        self.cursor = 0
        self.dropped = 0

    def get(self):
        n = len(self.items)
        for step in range(n):
            item = self.items[(self.cursor + step) % n]
            if not item.alive:
                self.cursor = (self.cursor + step + 1) % n
                return item
        self.dropped += 1
        return None

    def alive(self):
        return [i for i in self.items if i.alive]


class Enemy:
    speed = 3.0
    health = 3
    reward = 10
    radius = 0.6
    kind = "grunt"

    def __init__(self, ident, x, z):
        self.id = ident
        self.x = x
        self.z = z
        self.hp = self.health
        self.alive = True
        self.stun = 0.0
        self.phase = 0.0

    def move(self, tx, tz, dt):
        if self.stun > 0:
            self.stun -= dt
            return
        dx, dz = tx - self.x, tz - self.z
        d = math.sqrt(dx * dx + dz * dz) or 1.0
        self.x += dx / d * self.speed * dt
        self.z += dz / d * self.speed * dt

    def damage(self, amount):
        self.hp -= amount
        self.stun = 0.05
        if self.hp <= 0:
            self.alive = False
            return self.reward
        return 0


class Runner(Enemy):
    speed = 6.5
    health = 1
    reward = 15
    radius = 0.4
    kind = "runner"

    def move(self, tx, tz, dt):
        self.phase += dt * 7.0
        super().move(tx + math.sin(self.phase) * 3.0, tz + math.cos(self.phase) * 3.0, dt)


class Tank(Enemy):
    speed = 1.6
    health = 14
    reward = 60
    radius = 1.3
    kind = "tank"

    def damage(self, amount):
        return super().damage(max(1, amount - 1))


class Splitter(Enemy):
    speed = 2.4
    health = 5
    reward = 25
    radius = 0.9
    kind = "splitter"

    def children(self, next_id):
        return [Runner(next_id + i, self.x + (i - 1) * 0.8, self.z) for i in range(3)]


class Pickup:
    def __init__(self, kind, x, z):
        self.kind = kind
        self.x = x
        self.z = z
        self.age = 0.0


WEAPONS = {
    "pistol": {"rate": 0.22, "pellets": 1, "spread": 0.02, "damage": 2, "pierce": 0, "ammo": None},
    "shotgun": {"rate": 0.55, "pellets": 7, "spread": 0.45, "damage": 1, "pierce": 0, "ammo": 40},
    "rifle": {"rate": 0.09, "pellets": 1, "spread": 0.07, "damage": 2, "pierce": 1, "ammo": 150},
    "rail": {"rate": 0.9, "pellets": 1, "spread": 0.0, "damage": 12, "pierce": 5, "ammo": 20},
}


class Game(Node):
    max_pickups = 12

    def _ready(self):
        self.rng = random.Random(1234)
        self.bullets = Pool(Bullet, 160)
        self.reset("start")
        self.history = []

    def reset(self, why):
        self.px, self.pz = 0.0, 0.0
        self.angle = 0.0
        self.health = 100
        self.score = 0
        self.wave = 0
        self.combo = 0
        self.combo_timer = 0.0
        self.cooldown = 0.0
        self.weapon = "pistol"
        self.ammo = {name: spec["ammo"] for name, spec in WEAPONS.items()}
        self.enemies = []
        self.pickups = []
        self.kills = {}
        self.next_id = 1
        self.spawn_queue = []
        self.rest = 1.0
        self.paused = False
        self.why = why
        for b in self.bullets.items:
            b.alive = False

    def start_wave(self):
        self.wave += 1
        count = 6 + self.wave * 5
        kinds = [Enemy] * 6 + [Runner] * min(self.wave, 6) + [Tank] * (self.wave // 3) + [Splitter] * (self.wave // 4)
        self.spawn_queue = [self.rng.choice(kinds) for _ in range(count)]

    def spawn_one(self):
        cls = self.spawn_queue.pop()
        side = self.rng.randint(0, 3)
        along = self.rng.uniform(-ARENA, ARENA)
        x, z = [(along, -ARENA), (along, ARENA), (-ARENA, along), (ARENA, along)][side]
        self.enemies.append(cls(self.next_id, x, z))
        self.next_id += 1

    def aim(self):
        nearest = min(self.enemies, key=lambda e: (e.x - self.px) ** 2 + (e.z - self.pz) ** 2, default=None)
        if nearest is not None:
            self.angle = math.atan2(nearest.z - self.pz, nearest.x - self.px)
        else:
            self.angle += mouse_delta().x * 0.01

    def shoot(self):
        spec = WEAPONS[self.weapon]
        if self.ammo[self.weapon] is not None:
            if self.ammo[self.weapon] <= 0:
                self.weapon = "pistol"
                return
            self.ammo[self.weapon] -= 1
        for i in range(spec["pellets"]):
            b = self.bullets.get()
            if b is None:
                break
            offset = self.rng.uniform(-spec["spread"], spec["spread"]) if spec["spread"] else 0.0
            b.fire(self.px, self.pz, self.angle + offset, spec["damage"], spec["pierce"])
        self.cooldown = spec["rate"]

    def read_input(self, dt):
        dx = (1 if keyboard_check(KEY_D) else 0) - (1 if keyboard_check(KEY_A) else 0)
        dz = (1 if keyboard_check(KEY_S) else 0) - (1 if keyboard_check(KEY_W) else 0)
        if dx and dz:
            dx *= 0.7071
            dz *= 0.7071
        speed = 11.0 if keyboard_check(KEY_LEFT_SHIFT) else 8.0
        self.px = max(-ARENA, min(ARENA, self.px + dx * speed * dt))
        self.pz = max(-ARENA, min(ARENA, self.pz + dz * speed * dt))
        for key, name in [(KEY_1, "pistol"), (KEY_2, "shotgun"), (KEY_3, "rifle"), (KEY_4, "rail")]:
            if keyboard_check_pressed(key) and (self.ammo[name] is None or self.ammo[name] > 0):
                self.weapon = name
        if keyboard_check_pressed(KEY_P):
            self.paused = not self.paused

    def collide(self):
        grid = {}
        for e in self.enemies:
            grid.setdefault((int(e.x // 4), int(e.z // 4)), []).append(e)
        for b in self.bullets.items:
            if not b.alive:
                continue
            cx, cz = int(b.x // 4), int(b.z // 4)
            for gx in (cx - 1, cx, cx + 1):
                for gz in (cz - 1, cz, cz + 1):
                    for e in grid.get((gx, gz), ()):
                        if not b.alive or not e.alive or e.id in b.hits:
                            continue
                        if (e.x - b.x) ** 2 + (e.z - b.z) ** 2 <= (e.radius + 0.2) ** 2:
                            self.hit(b, e)

    def hit(self, bullet, enemy):
        bullet.hits.append(enemy.id)
        gained = enemy.damage(bullet.damage)
        if gained:
            self.combo += 1
            self.combo_timer = 2.0
            self.score += gained * (1 + self.combo // 10)
            self.kills[enemy.kind] = self.kills.get(enemy.kind, 0) + 1
            if isinstance(enemy, Splitter):
                born = enemy.children(self.next_id)
                self.next_id += len(born)
                self.enemies.extend(born)
            if self.rng.random() < 0.15 and len(self.pickups) < self.max_pickups:
                kind = self.rng.choice(["health", "shotgun", "rifle", "rail"])
                self.pickups.append(Pickup(kind, enemy.x, enemy.z))
        if bullet.pierce <= 0:
            bullet.alive = False
        else:
            bullet.pierce -= 1

    def collect(self, dt):
        keep = []
        for p in self.pickups:
            p.age += dt
            if (p.x - self.px) ** 2 + (p.z - self.pz) ** 2 < 2.25:
                if p.kind == "health":
                    self.health = min(100, self.health + 25)
                else:
                    self.ammo[p.kind] += WEAPONS[p.kind]["ammo"] // 2
                    self.weapon = p.kind
            elif p.age < 15.0:
                keep.append(p)
        self.pickups = keep

    def step(self, dt):
        if not self.enemies and not self.spawn_queue:
            self.rest -= dt
            if self.rest <= 0:
                self.start_wave()
                self.rest = 2.0
        if self.spawn_queue and len(self.enemies) < 90 and self.rng.random() < min(0.9, 0.1 * self.wave):
            self.spawn_one()
        self.aim()
        self.cooldown -= dt
        trigger = mouse_check_button(MOUSE_LEFT) or keyboard_check(KEY_SPACE) or (self.enemies and frame_count() % 3 == 0)
        if trigger and self.cooldown <= 0:
            self.shoot()
        for b in self.bullets.items:
            if b.alive:
                b.x += b.vx * dt
                b.z += b.vz * dt
                b.life -= dt
                if b.life <= 0 or abs(b.x) > ARENA + 2 or abs(b.z) > ARENA + 2:
                    b.alive = False
        for e in self.enemies:
            e.move(self.px, self.pz, dt * (1.0 + self.wave * 0.15))
            if (e.x - self.px) ** 2 + (e.z - self.pz) ** 2 < (e.radius + 0.5) ** 2:
                self.health -= 7 if isinstance(e, Tank) else 3
                e.alive = e.alive and not isinstance(e, Runner)
        self.collide()
        self.enemies = [e for e in self.enemies if e.alive]
        self.collect(dt)
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo = 0
        if self.health <= 0:
            best = sorted(self.kills.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
            summary = ", ".join(f"{kind}x{n}" for kind, n in best)
            self.history.append(f"wave {self.wave:2d} score {self.score:6,d} [{summary}]")
            self.history = self.history[-8:]
            self.reset("died")

    def draw(self):
        hud_text(10, 10, f"HP {self.health:3d}  SCORE {self.score:07d}  WAVE {self.wave}")
        hud_text(10, 30, f"{self.weapon.upper():<8}{self.ammo[self.weapon] if self.ammo[self.weapon] is not None else '--':>4}")
        if self.combo > 1:
            hud_text(10, 50, "combo x%d (%.1fs)" % (self.combo, self.combo_timer))
        for i, line in enumerate(reversed(self.history[-3:])):
            hud_text(10, 80 + i * 16, line)
        counts = {}
        for e in self.enemies:
            counts[e.kind] = counts.get(e.kind, 0) + 1
        self.radar = " ".join(f"{k}:{counts[k]}" for k in sorted(counts))
        hud_text(600, 10, self.radar)

    def _process(self, delta):
        self.read_input(delta)
        if not self.paused:
            self.step(delta)
        self.draw()
