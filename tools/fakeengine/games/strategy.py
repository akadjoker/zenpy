# Real-time strategy: 2000 units of two armies, a spatial hash grid, squads with orders, bases that build more.
import math
import random

MAP = 400.0
CELL = 8.0
UNITS = 2000
SLICE = 30

TYPES = {
    "soldier": (40, 6, 2.0, 6.0, 0.8, 20),
    "archer": (24, 5, 14.0, 5.0, 1.4, 30),
    "knight": (90, 12, 2.2, 9.0, 1.1, 70),
    "healer": (30, -6, 8.0, 5.5, 1.0, 50),
}


class Stats:
    def __init__(self, name):
        self.name = name
        self.health, self.damage, self.reach, self.speed, self.reload, self.cost = TYPES[name]


STATS = {name: Stats(name) for name in TYPES}


class Unit:
    def __init__(self, ident, team, kind, x, y):
        self.id = ident
        self.team = team
        self.kind = STATS[kind]
        self.x = x
        self.y = y
        self.hp = self.kind.health
        self.cool = 0.0
        self.target = None
        self.goal = None
        self.cell = None
        self.squad = None
        self.kills = 0

    def distance2(self, other):
        return (self.x - other.x) * (self.x - other.x) + (self.y - other.y) * (self.y - other.y)

    def alive(self):
        return self.hp > 0


class Grid:
    def __init__(self, size):
        self.size = size
        self.cells = {}

    def key(self, x, y):
        return int(x // self.size) * 1000 + int(y // self.size)

    def insert(self, unit):
        k = self.key(unit.x, unit.y)
        unit.cell = k
        bucket = self.cells.get(k)
        if bucket is None:
            self.cells[k] = [unit]
        else:
            bucket.append(unit)

    def remove(self, unit):
        bucket = self.cells[unit.cell]
        bucket.remove(unit)
        if not bucket:
            del self.cells[unit.cell]

    def update(self, unit):
        k = self.key(unit.x, unit.y)
        if k != unit.cell:
            self.remove(unit)
            self.insert(unit)

    def nearest(self, unit, radius, want_enemy):
        best, best_d = None, radius * radius
        reach = int(radius // self.size) + 1
        cx, cy = int(unit.x // self.size), int(unit.y // self.size)
        for gx in range(cx - reach, cx + reach + 1):
            for gy in range(cy - reach, cy + reach + 1):
                for other in self.cells.get(gx * 1000 + gy, ()):
                    if (other.team != unit.team) != want_enemy or other is unit or other.hp <= 0:
                        continue
                    if not want_enemy and other.hp >= other.kind.health:
                        continue
                    d = unit.distance2(other)
                    if d < best_d or (d == best_d and best is not None and other.id < best.id):
                        best, best_d = other, d
        return best


class Squad:
    def __init__(self, team, number, rally):
        self.team = team
        self.number = number
        self.rally = rally
        self.members = []
        self.order = "hold"

    def centre(self):
        if not self.members:
            return self.rally
        n = len(self.members)
        return (sum(u.x for u in self.members) / n, sum(u.y for u in self.members) / n)

    def __repr__(self):
        return "Squad(%d,%d,%s,%d)" % (self.team, self.number, self.order, len(self.members))


class Base:
    def __init__(self, team, x, y):
        self.team = team
        self.x, self.y = x, y
        self.gold = 400
        self.queue = []
        self.built = {name: 0 for name in TYPES}

    def plan(self, rng, counts):
        weights = {"soldier": 5, "archer": 3, "knight": 2, "healer": 1}
        total = sum(counts.values()) or 1
        scores = [(weights[k] / 11.0 - counts.get(k, 0) / total + rng.random() * 0.1, k) for k in weights]
        scores.sort(reverse=True)
        self.queue.append(scores[0][1])

    def produce(self):
        while self.queue and self.gold >= STATS[self.queue[0]].cost:
            name = self.queue.pop(0)
            self.gold -= STATS[name].cost
            self.built[name] += 1
            yield name


class Game(Node):
    def _ready(self):
        self.rng = random.Random(99)
        self.grid = Grid(CELL)
        self.units = []
        self.next_id = 0
        self.bases = [Base(0, 40.0, MAP / 2), Base(1, MAP - 40.0, MAP / 2)]
        self.squads = [Squad(team, n, (self.bases[team].x, 60.0 + n * 40.0)) for team in (0, 1) for n in range(8)]
        self.losses = [0, 0]
        self.events = []
        self.selected = []
        self.wins = [0, 0]
        for i in range(UNITS):
            team = i % 2
            kind = ("soldier", "soldier", "archer", "knight", "soldier", "healer", "archer", "soldier")[i // 2 % 8]
            base = self.bases[team]
            self.spawn(team, kind, base.x + self.rng.uniform(-30, 30), self.rng.uniform(20, MAP - 20))

    def spawn(self, team, kind, x, y):
        self.next_id += 1
        unit = Unit(self.next_id, team, kind, x, y)
        squads = [s for s in self.squads if s.team == team]
        unit.squad = min(squads, key=lambda s: (len(s.members), s.number))
        unit.squad.members.append(unit)
        self.units.append(unit)
        self.grid.insert(unit)
        return unit

    def command(self):
        enemy_centres = {}
        for s in self.squads:
            if s.members:
                enemy_centres.setdefault(1 - s.team, []).append(s.centre())
        for s in self.squads:
            targets = enemy_centres.get(s.team)
            cx, cy = s.centre()
            strength = sum(u.hp for u in s.members)
            if not targets or strength < 300:
                s.order = "regroup"
                s.rally = (self.bases[s.team].x, 40.0 + s.number * 45.0)
            else:
                s.order = "attack"
                s.rally = min(targets, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2)

    def think(self, unit):
        stats = unit.kind
        if stats.damage < 0:
            unit.target = self.grid.nearest(unit, 16.0, False)
        else:
            unit.target = self.grid.nearest(unit, max(18.0, stats.reach), True)
        if unit.target is None:
            jitter = (unit.id % 7 - 3) * 2.0
            unit.goal = (unit.squad.rally[0] + jitter, unit.squad.rally[1] + (unit.id % 11 - 5) * 1.5)
        else:
            unit.goal = None

    def act(self, unit, dt):
        stats = unit.kind
        unit.cool -= dt
        target = unit.target
        if target is not None:
            if target.hp <= 0 or (stats.damage < 0 and target.hp >= target.kind.health):
                unit.target = None
                return
            dx, dy = target.x - unit.x, target.y - unit.y
            d = math.hypot(dx, dy)
            if d <= stats.reach:
                if unit.cool <= 0:
                    unit.cool = stats.reload
                    target.hp = min(target.kind.health, target.hp - stats.damage)
                    if target.hp <= 0:
                        unit.kills += 1
                        self.bases[unit.team].gold += target.kind.cost // 3
                return
        elif unit.goal is not None:
            dx, dy = unit.goal[0] - unit.x, unit.goal[1] - unit.y
            d = math.hypot(dx, dy)
            if d < 1.0:
                return
        else:
            return
        step = min(d, stats.speed * dt)
        unit.x = max(0.0, min(MAP, unit.x + dx / d * step))
        unit.y = max(0.0, min(MAP, unit.y + dy / d * step))
        self.grid.update(unit)

    def bury(self):
        dead = [u for u in self.units if u.hp <= 0]
        if not dead:
            return
        for u in dead:
            self.grid.remove(u)
            u.squad.members.remove(u)
            self.losses[u.team] += 1
        gone = {u.id for u in dead}
        self.units = [u for u in self.units if u.id not in gone]
        self.selected = [i for i in self.selected if i not in gone]

    def economy(self, frame):
        counts = [{}, {}]
        for u in self.units:
            counts[u.team][u.kind.name] = counts[u.team].get(u.kind.name, 0) + 1
        for base in self.bases:
            base.gold += 150
            alive = sum(counts[base.team].values())
            while len(base.queue) < 20 and alive + len(base.queue) < UNITS // 2:
                base.plan(self.rng, counts[base.team])
            for name in base.produce():
                self.spawn(base.team, name, base.x + self.rng.uniform(-10, 10), base.y + self.rng.uniform(-60, 60))
        sizes = [sum(counts[0].values()), sum(counts[1].values())]
        if min(sizes) < UNITS // 5:
            winner = 0 if sizes[0] > sizes[1] else 1
            self.wins[winner] += 1
            self.events.append(f"f{frame}: team {winner} wins {sizes[winner]} to {sizes[1 - winner]}")
            self.events = self.events[-6:]
            loser = self.bases[1 - winner]
            for i in range(UNITS // 4):
                self.spawn(loser.team, ("soldier", "archer", "knight")[i % 3], loser.x + self.rng.uniform(-30, 30),
                           self.rng.uniform(20, MAP - 20))

    def report(self):
        by_kind = {}
        for u in self.units:
            team_kind = (u.team, u.kind.name)
            n, hp = by_kind.get(team_kind, (0, 0))
            by_kind[team_kind] = (n + 1, hp + u.hp)
        lines = [f"{'AB'[t]}:{k:<8}{n:5d} hp {hp / n:6.1f}" for (t, k), (n, hp) in sorted(by_kind.items())]
        heroes = sorted(self.units, key=lambda u: (-u.kills, u.id))[:5]
        lines.append("heroes " + " ".join(f"{u.kind.name[0]}{u.id}:{u.kills}" for u in heroes))
        return lines

    def _process(self, delta):
        frame = frame_count()
        if frame % 60 == 1:
            self.command()
        units = self.units
        for i in range(frame % SLICE, len(units), SLICE):
            self.think(units[i])
        for i in range(frame % 8, len(units), 8):
            if units[i].hp > 0:
                self.act(units[i], delta * 8)
        self.bury()
        if frame % 90 == 0:
            self.economy(frame)
        if mouse_check_button_pressed(MOUSE_LEFT):
            at = mouse_position()
            wx, wy = at.x / 1280.0 * MAP, at.y / 720.0 * MAP
            picked = [u for u in self.units if abs(u.x - wx) < 20 and abs(u.y - wy) < 20 and u.team == 0]
            self.selected = [u.id for u in picked[:40]]
        if frame % 100 == 0:
            self.panel = self.report()
            for i, line in enumerate(self.panel):
                hud_text(8, 8 + i * 14, line)
        hud_text(8, 700, f"units {len(self.units)} losses {self.losses[0]}/{self.losses[1]} sel {len(self.selected)}")
