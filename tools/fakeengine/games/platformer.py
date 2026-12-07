# Side-scrolling platformer on a tile map: coyote time, jump buffering, moving platforms, patrolling creatures.
import math
import random

TILE = 1.0
GRAVITY = -38.0
JUMP = 14.5
CHUNKS = {
    "flat": ["        ", "        ", "        ", "   o    ", "        ", "########"],
    "gap": ["        ", "        ", "   oo   ", "        ", "        ", "###  ###"],
    "stairs": ["        ", "      o ", "     ## ", "   ##   ", " ##     ", "########"],
    "spikes": ["        ", "        ", "  o  o  ", "        ", "   ^^   ", "########"],
    "ledge": ["    o   ", "   ###  ", "        ", " ##     ", "        ", "########"],
    "pit": ["        ", "   o    ", "  ===   ", "        ", "        ", "##    ##"],
    "tower": ["  o     ", "  ##    ", "     ## ", "  ##    ", "     ## ", "########"],
}
SOLID = {"#", "="}


class TileMap:
    def __init__(self, rows):
        self.rows = [list(r) for r in rows]
        self.height = len(self.rows)
        self.width = len(self.rows[0])

    def __getitem__(self, pos):
        x, y = pos
        if x < 0 or x >= self.width:
            return "#"
        if y < 0 or y >= self.height:
            return " "
        return self.rows[self.height - 1 - y][x]

    def set_tile(self, x, y, value):
        self.rows[self.height - 1 - y][x] = value

    def solid(self, x, y):
        return self[int(math.floor(x)), int(math.floor(y))] in SOLID

    def find(self, char):
        return [(x, y) for y in range(self.height) for x in range(self.width) if self[x, y] == char]


class Body:
    width = 0.7
    height = 0.9

    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.grounded = False
        self.bumped = False

    def corners(self, x, y):
        half = self.width / 2
        for cx in (x - half, x + half):
            for cy in (y, y + self.height / 2, y + self.height):
                yield (cx, cy)

    def blocked(self, level, x, y):
        return any(level.solid(cx, cy) for cx, cy in self.corners(x, y))

    def physics(self, level, dt):
        self.vy = max(-30.0, self.vy + GRAVITY * dt)
        self.bumped = False
        nx = self.x + self.vx * dt
        if self.blocked(level, nx, self.y):
            self.bumped = True
            self.vx = 0.0
        else:
            self.x = nx
        ny = self.y + self.vy * dt
        self.grounded = False
        if self.blocked(level, self.x, ny):
            if self.vy < 0:
                self.grounded = True
                self.y = math.floor(self.y + 0.001)
            self.vy = 0.0
        else:
            self.y = ny

    def overlaps(self, other):
        return (abs(self.x - other.x) < (self.width + other.width) / 2 and
                self.y < other.y + other.height and other.y < self.y + self.height)


class Hero(Body):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.coyote = 0.0
        self.buffer = 0.0
        self.facing = 1
        self.state = "idle"
        self.handlers = {"idle": self.on_idle, "run": self.on_run, "air": self.on_air, "hurt": self.on_hurt}
        self.timer = 0.0
        self.trail = []

    def change(self, state):
        if state != self.state:
            self.trail.append(self.state[0] + ">" + state[0])
            self.trail = self.trail[-12:]
            self.state = state
            self.timer = 0.0

    def on_idle(self, move, dt):
        self.vx *= 0.8
        if move:
            self.change("run")
        if not self.grounded:
            self.change("air")

    def on_run(self, move, dt):
        self.vx = self.vx * 0.7 + move * 7.5 * 0.3
        if not move and abs(self.vx) < 0.3:
            self.change("idle")
        if not self.grounded:
            self.change("air")

    def on_air(self, move, dt):
        self.vx = self.vx * 0.92 + move * 7.5 * 0.08
        if self.grounded:
            self.change("run" if move else "idle")

    def on_hurt(self, move, dt):
        if self.timer > 0.4:
            self.change("air")

    def update(self, level, move, jump_pressed, jump_held, dt):
        self.timer += dt
        self.coyote = 0.1 if self.grounded else max(0.0, self.coyote - dt)
        self.buffer = 0.12 if jump_pressed else max(0.0, self.buffer - dt)
        if move:
            self.facing = 1 if move > 0 else -1
        self.handlers[self.state](move, dt)
        if self.buffer > 0 and self.coyote > 0 and self.state != "hurt":
            self.vy = JUMP
            self.buffer = self.coyote = 0.0
            self.change("air")
        if not jump_held and self.vy > 5.0:
            self.vy = 5.0
        self.physics(level, dt)

    def hurt(self, from_x):
        self.vx = 6.0 if self.x >= from_x else -6.0
        self.vy = 8.0
        self.change("hurt")


class Creature(Body):
    width = 0.8
    height = 0.7

    def __init__(self, x, y, speed):
        super().__init__(x, y)
        self.dir = -1
        self.speed = speed
        self.dead = False

    def update(self, level, dt):
        ahead = self.x + self.dir * (self.width / 2 + 0.1)
        if self.grounded and not level.solid(ahead, self.y - 0.5):
            self.dir *= -1
        self.vx = self.dir * self.speed
        self.physics(level, dt)
        if self.bumped:
            self.dir = -self.dir
        if self.y < -3:
            self.dead = True


class Lift:
    def __init__(self, x, y, span, period):
        self.x, self.base, self.span, self.period = x, y, span, period
        self.y = y
        self.t = 0.0

    def update(self, dt):
        self.t = (self.t + dt) % self.period
        previous = self.y
        self.y = self.base + self.span * (0.5 - 0.5 * math.cos(2 * math.pi * self.t / self.period))
        return self.y - previous


def build_level(number, rng):
    names = ["flat"] + [rng.choice(list(CHUNKS)) for _ in range(6 + number % 5)] + ["flat"]
    rows = ["".join(CHUNKS[name][i] for name in names) for i in range(len(CHUNKS["flat"]))]
    return names, TileMap(rows)


class Game(Node):
    lives_at_start = 5

    def _ready(self):
        self.rng = random.Random(77)
        self.level_number = 0
        self.coins_total = 0
        self.lives = self.lives_at_start
        self.log = []
        self.best = {}
        self.new_level()

    def new_level(self):
        self.level_number += 1
        self.names, self.level = build_level(self.level_number, self.rng)
        self.coins = set(self.level.find("o"))
        self.spikes = set(self.level.find("^"))
        self.hero = Hero(1.5, 1.0)
        self.checkpoint = (1.5, 1.0)
        self.creatures = [Creature(8.0 * i + 4.5, 1.0, 1.5 + self.rng.random() * 2)
                          for i in range(1, len(self.names) - 1) if self.rng.random() < 0.6]
        self.lifts = [Lift(8.0 * i + 4.0, 1.0, 2.5, 3.0 + i % 3)
                      for i, name in enumerate(self.names) if name in ("gap", "pit")]
        self.time = 0.0
        self.camera = 0.0

    def controls(self):
        move = int(keyboard_check(KEY_D) or keyboard_check(KEY_RIGHT)) - int(keyboard_check(KEY_A))
        if frame_count() % 1800 < 1200:
            move = 1
        pressed = keyboard_check_pressed(KEY_SPACE)
        held = keyboard_check(KEY_SPACE)
        probe_x = self.hero.x + 0.9 * (move or self.hero.facing)
        wall = self.level.solid(probe_x, self.hero.y + 0.2)
        hole = not any(self.level.solid(probe_x, self.hero.y - d) for d in (0.5, 1.5, 2.5))
        if self.hero.grounded and (wall or hole or (int(probe_x), int(self.hero.y)) in self.spikes):
            pressed, held = True, True
        if self.hero.vy > 0:
            held = True
        return move, pressed, held

    def die(self, why):
        self.lives -= 1
        self.log.append(f"L{self.level_number}:{why}@{self.hero.x:.1f}")
        self.log = self.log[-10:]
        if self.lives <= 0:
            self.best[self.level_number] = max(self.best.get(self.level_number, 0), self.coins_total)
            self.lives = self.lives_at_start
            self.coins_total = 0
            self.level_number = 0
            self.new_level()
        else:
            self.hero = Hero(*self.checkpoint)

    def step(self, dt):
        self.time += dt
        move, pressed, held = self.controls()
        hero = self.hero
        hero.update(self.level, move, pressed, held, dt)
        for lift in self.lifts:
            rise = lift.update(dt)
            if abs(hero.x - lift.x) < 1.2 and lift.y - 0.4 <= hero.y <= lift.y + 0.3 and hero.vy <= 0:
                hero.y = lift.y + max(0.0, rise)
                hero.vy = 0.0
                hero.grounded = True
        for c in self.creatures:
            c.update(self.level, dt)
            if not c.dead and hero.overlaps(c):
                if hero.vy < -1.0:
                    c.dead = True
                    hero.vy = JUMP * 0.7
                    self.coins_total += 3
                elif hero.state != "hurt":
                    hero.hurt(c.x)
                    self.die("creature")
                    hero = self.hero
        self.creatures = [c for c in self.creatures if not c.dead]
        here = {(int(hero.x), int(hero.y)), (int(hero.x), int(hero.y + 0.8))}
        got = self.coins & here
        if got:
            self.coins -= got
            self.coins_total += len(got)
            for x, y in sorted(got):
                self.level.set_tile(x, y, " ")
        if here & self.spikes:
            self.die("spikes")
        elif hero.y < -2.0:
            self.die("fell")
        elif hero.grounded and int(hero.x) % 16 == 0 and hero.x > self.checkpoint[0]:
            self.checkpoint = (hero.x, hero.y)
        if self.hero.x > self.level.width - 3 or self.time > 40.0:
            self.log.append("clear" if self.hero.x > self.level.width - 3 else "timeout")
            self.new_level()
        self.camera += (self.hero.x - self.camera) * min(1.0, dt * 5)

    def render(self):
        left = max(0, int(self.camera) - 12)
        view = []
        for y in range(self.level.height - 1, -1, -1):
            line = "".join(self.level[x, y] for x in range(left, min(self.level.width, left + 24)))
            view.append(line)
        hx, hy = int(self.hero.x) - left, self.level.height - 1 - int(self.hero.y)
        if 0 <= hy < len(view) and 0 <= hx < len(view[hy]):
            view[hy] = view[hy][:hx] + "@" + view[hy][hx + 1:]
        self.view = "\n".join(view)
        for i, line in enumerate(view):
            hud_text(0, i * 16, line)
        hud_text(0, 200, f"level {self.level_number} coins {self.coins_total:3d} lives {'*' * self.lives}")

    def _process(self, delta):
        if keyboard_check_pressed(KEY_R):
            self.die("restart")
        self.step(delta)
        self.render()
