#!/usr/bin/env python3
"""Predator / prey ecosystem simulation.

Grass grows on a toroidal grid, rabbits eat grass, foxes hunt rabbits.
Every animal is a small state machine (wander, forage, flee, hunt, rest,
mate). The world is checkpointed to JSON half way, restored, and the run is
continued from the restored copy; both must agree. Statistics are printed at
the end.
"""

import json
import math
import os
import random


WIDTH = 36
HEIGHT = 24
TICKS = 220
if os.getenv("ECO_LEVEL") == "small":  # the GC stress build and valgrind: a smaller world, fewer ticks
    TICKS = 110
    WIDTH = 22
    HEIGHT = 14
SEED = 9001

# states
WANDER = "wander"
FORAGE = "forage"
FLEE = "flee"
HUNT = "hunt"
REST = "rest"
MATE = "mate"
DEAD = "dead"

NEIGHBORS8 = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]


def wrap(x, y):
    return x % WIDTH, y % HEIGHT


def torus_distance(a, b):
    dx = abs(a[0] - b[0])
    dy = abs(a[1] - b[1])
    dx = min(dx, WIDTH - dx)
    dy = min(dy, HEIGHT - dy)
    return max(dx, dy)


def step_towards(src, dst):
    """One king-move step from src to dst on the torus."""
    def axis(a, b, size):
        d = (b - a) % size
        if d == 0:
            return 0
        return 1 if d <= size // 2 else -1
    return wrap(src[0] + axis(src[0], dst[0], WIDTH), src[1] + axis(src[1], dst[1], HEIGHT))


def step_away(src, threat):
    dx, dy = step_towards(src, threat)
    sx, sy = src
    return wrap(sx - (dx - sx), sy - (dy - sy))


# ---------------------------------------------------------------------------
# Generators
# ---------------------------------------------------------------------------

def ring(center, radius):
    """Yield the cells at exactly Chebyshev distance `radius`."""
    cx, cy = center
    if radius == 0:
        yield center
        return
    for dx in range(-radius, radius + 1):
        for dy in (-radius, radius):
            yield wrap(cx + dx, cy + dy)
    for dy in range(-radius + 1, radius):
        for dx in (-radius, radius):
            yield wrap(cx + dx, cy + dy)


def spiral(center, max_radius):
    for r in range(max_radius + 1):
        for cell in ring(center, r):  # zen: no yield from (J47)
            yield cell


def chunked(seq, size):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def pairwise(items):
    it = iter(items)
    try:
        prev = next(it)
    except StopIteration:
        return
    for cur in it:
        yield (prev, cur)  # zen: a yielded tuple takes parentheses (J47)
        prev = cur


def running_mean(values):
    total = 0.0
    for i, v in enumerate(values, 1):
        total += v
        yield total / i


# ---------------------------------------------------------------------------
# Event counters built from closures
# ---------------------------------------------------------------------------

def make_counter(start=0):
    count = start

    def bump(n=1):
        nonlocal count
        count += n
        return count

    def value():
        return count

    def reset():
        nonlocal count
        old, count = count, start
        return old
    return bump, value, reset


def make_tracker():
    """Track min / max / last of a series."""
    lo = math.inf
    hi = -math.inf
    last = None
    samples = 0

    def push(v):
        nonlocal lo, hi, last, samples
        lo = min(lo, v)
        hi = max(hi, v)
        last = v
        samples += 1

    def report():
        return {"min": lo, "max": hi, "last": last, "n": samples}
    return push, report


def logged(tag, sink):
    """Decorator that records each call of a method into `sink`."""
    def deco(fn):
        def wrapper(*args, **kwargs):
            sink[tag] = sink.get(tag, 0) + 1
            return fn(*args, **kwargs)
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco


CALLS = {}


# ---------------------------------------------------------------------------
# Animals
# ---------------------------------------------------------------------------

# zen: a class variable cannot be written through its class (J47): the id counter is a module variable
_animal_ids = 0


class Animal:
    species = "animal"
    glyph = "?"
    max_energy = 100
    move_cost = 1
    sight = 4
    max_age = 100
    litter = (1, 2)
    mate_energy = 60

    def __init__(self, pos, energy=None, *, aid=None, age=0, generation=0, **traits):
        global _animal_ids
        if aid is None:
            _animal_ids += 1
            aid = _animal_ids
        else:
            _animal_ids = max(_animal_ids, aid)
        self.aid = aid
        self.pos = pos
        self.energy = energy if energy is not None else self.max_energy // 2
        self.age = age
        self.generation = generation
        self.state = WANDER
        self.state_time = 0
        self.traits = {"speed": 1.0, "caution": 0.5}
        self.traits.update(traits)
        self.history = []   # (tick, old_state, new_state)

    # dunders ---------------------------------------------------------------
    def __repr__(self):
        return (f"{type(self).__name__}(aid={self.aid}, pos={self.pos}, "
                f"energy={self.energy}, state={self.state!r})")

    def __str__(self):
        return f"{self.species}#{self.aid}[{self.state}]"

    def __eq__(self, other):
        return isinstance(other, Animal) and self.aid == other.aid

    def __hash__(self):
        return hash(("animal", self.aid))

    def __lt__(self, other):
        return (self.energy, -self.aid) < (other.energy, -other.aid)

    def __bool__(self):
        return self.state != DEAD

    # state machine ---------------------------------------------------------
    def set_state(self, new_state, tick):
        if new_state != self.state:
            self.history.append((tick, self.state, new_state))
            self.state = new_state
            self.state_time = 0

    def alive(self):
        return self.state != DEAD

    def die(self, tick, cause, world):
        self.set_state(DEAD, tick)
        world.deaths[(self.species, cause)] = world.deaths.get((self.species, cause), 0) + 1

    def tick(self, world, t):
        if not self:
            return
        self.age += 1
        self.state_time += 1
        self.energy -= self.move_cost
        if self.energy <= 0:
            self.die(t, "starved", world)
            return
        if self.age > self.max_age:
            self.die(t, "old", world)
            return
        handler = getattr(self, "on_" + self.state)
        handler(world, t)

    def on_wander(self, world, t):
        self.move(world, world.rng.choice(NEIGHBORS8))
        self.think(world, t)

    def on_rest(self, world, t):
        self.energy += 2
        if self.state_time >= 3:
            self.set_state(WANDER, t)

    def on_mate(self, world, t):
        partner = world.find_partner(self)
        if partner is None or self.state_time > 6:
            self.set_state(WANDER, t)
            return
        if torus_distance(self.pos, partner.pos) > 1:
            self.pos = step_towards(self.pos, partner.pos)
            return
        lo, hi = self.litter
        kids = world.rng.randint(lo, hi)
        self.energy //= 2
        partner.energy //= 2
        for _ in range(kids):
            traits = {k: round((v + partner.traits[k]) / 2 + world.rng.uniform(-0.05, 0.05), 3)
                      for k, v in self.traits.items()}
            world.spawn(type(self), self.pos, energy=self.energy // 2 + 10,
                        generation=max(self.generation, partner.generation) + 1, **traits)
        world.births[self.species] = world.births.get(self.species, 0) + kids
        self.set_state(REST, t)
        partner.set_state(REST, t)

    def think(self, world, t):
        pass

    def move(self, world, delta):
        dx, dy = delta
        self.pos = wrap(self.pos[0] + dx, self.pos[1] + dy)

    def can_mate(self):
        return self.energy >= self.mate_energy and self.age > 8 and self.state in (WANDER, FORAGE)

    # persistence -----------------------------------------------------------
    def to_dict(self):
        return {"species": self.species, "aid": self.aid, "pos": list(self.pos),
                "energy": self.energy, "age": self.age, "gen": self.generation,
                "state": self.state, "state_time": self.state_time,
                "traits": self.traits, "history": [list(h) for h in self.history]}

    @staticmethod
    def from_dict(d):
        cls = SPECIES[d["species"]]
        a = cls(tuple(d["pos"]), d["energy"], aid=d["aid"], age=d["age"],
                generation=d["gen"], **d["traits"])
        a.state = d["state"]
        a.state_time = d["state_time"]
        a.history = [tuple(h) for h in d["history"]]
        return a


class Rabbit(Animal):
    species = "rabbit"
    glyph = "r"
    max_energy = 40
    move_cost = 1
    sight = 3
    max_age = 70
    litter = (1, 3)
    mate_energy = 22

    def think(self, world, t):
        fox = world.nearest(self.pos, Fox, self.sight)
        if fox is not None:
            self.set_state(FLEE, t)
        elif self.can_mate() and world.rng.random() < 0.25:
            self.set_state(MATE, t)
        elif self.energy < self.max_energy * 0.8:
            self.set_state(FORAGE, t)

    def on_forage(self, world, t):
        CALLS["rabbit_forage"] = CALLS.get("rabbit_forage", 0) + 1  # zen: no decorators on methods (J47): the count inline
        if world.grass_at(self.pos) >= 1:
            eaten = world.eat_grass(self.pos, 3)
            self.energy = min(self.max_energy, self.energy + eaten * 3)
            if self.energy >= self.max_energy * 0.9:
                self.set_state(WANDER, t)
            return
        target = world.best_grass_near(self.pos, self.sight)
        if target is None:
            self.on_wander(world, t)
        else:
            self.pos = step_towards(self.pos, target)
        self.think_flee(world, t)

    def think_flee(self, world, t):
        if world.nearest(self.pos, Fox, self.sight) is not None:
            self.set_state(FLEE, t)

    def on_flee(self, world, t):
        fox = world.nearest(self.pos, Fox, self.sight + 1)
        if fox is None:
            self.set_state(FORAGE, t)
            return
        self.pos = step_away(self.pos, fox.pos)
        if self.traits["speed"] > 1.0 and world.rng.random() < self.traits["speed"] - 1.0:
            self.pos = step_away(self.pos, fox.pos)
        # grab a mouthful on the way, and give up running when exhausted
        self.energy += self.world_nibble(world)
        if self.state_time > 5 and self.energy < self.max_energy // 4:
            self.set_state(FORAGE, t)

    def world_nibble(self, world):
        return world.eat_grass(self.pos, 1) * 2


class Fox(Animal):
    species = "fox"
    glyph = "F"
    max_energy = 90
    move_cost = 1
    sight = 5
    max_age = 140
    litter = (1, 2)
    mate_energy = 75

    def __init__(self, pos, energy=None, **kwargs):
        super().__init__(pos, energy, **kwargs)
        self.kills = 0
        self.target = None

    def think(self, world, t):
        if self.can_mate() and world.rng.random() < 0.08:
            self.set_state(MATE, t)
        elif self.energy < self.max_energy * 0.7:
            self.set_state(HUNT, t)

    def on_hunt(self, world, t):
        CALLS["fox_hunt"] = CALLS.get("fox_hunt", 0) + 1  # zen: no decorators on methods (J47): the count inline
        prey = world.nearest(self.pos, Rabbit, self.sight)
        if prey is None:
            self.target = None
            self.on_wander(world, t)
            if self.state_time > 12:
                self.set_state(REST, t)
            return
        self.target = prey.aid
        if torus_distance(self.pos, prey.pos) <= 1:
            chance = 0.6 - prey.traits["caution"] * 0.3
            if world.rng.random() < chance:
                self.pos = prey.pos
                prey.die(t, "eaten", world)
                self.energy = min(self.max_energy, self.energy + 30)
                self.kills += 1
                world.kill_log.append((t, self.aid, prey.aid))
                if self.energy > self.max_energy * 0.8:
                    self.set_state(REST, t)
            else:
                world.escapes += 1
        else:
            self.pos = step_towards(self.pos, prey.pos)

    def on_forage(self, world, t):
        # foxes do not graze; treat as hunting
        self.set_state(HUNT, t)

    def to_dict(self):
        d = super().to_dict()
        d["kills"] = self.kills
        return d

    @staticmethod
    def from_dict(d):
        f = Animal.from_dict(d)
        f.kills = d.get("kills", 0)
        return f


SPECIES = {cls.species: cls for cls in (Rabbit, Fox)}


# ---------------------------------------------------------------------------
# World
# ---------------------------------------------------------------------------

class World:
    def __init__(self, seed):
        self.seed = seed
        self.rng = random.Random(seed)
        self.t = 0
        self.grass = {}          # (x, y) -> amount
        self.rocks = set()
        self.animals = []
        self.births = {}
        self.deaths = {}         # (species, cause) -> count
        self.kill_log = []       # (tick, fox, rabbit)
        self.escapes = 0
        self.census = []         # (tick, rabbits, foxes, grass)
        self._index = None
        self.bump_spawn, self.spawned, _ = make_counter()

    def populate(self, rabbits, foxes):
        for y in range(HEIGHT):
            for x in range(WIDTH):
                if self.rng.random() < 0.05:
                    self.rocks.add((x, y))
                else:
                    self.grass[(x, y)] = self.rng.randint(0, 5)
        for _ in range(rabbits):
            self.spawn(Rabbit, self.random_free(), energy=self.rng.randint(15, 35),
                       age=self.rng.randint(0, 30),
                       speed=round(self.rng.uniform(0.9, 1.3), 3),
                       caution=round(self.rng.uniform(0.2, 0.8), 3))
        for _ in range(foxes):
            self.spawn(Fox, self.random_free(), energy=self.rng.randint(50, 80),
                       age=self.rng.randint(0, 40))

    def random_free(self):
        while True:
            p = (self.rng.randrange(WIDTH), self.rng.randrange(HEIGHT))
            if p not in self.rocks:
                return p

    def spawn(self, cls, pos, *args, **kwargs):
        a = cls(pos, *args, **kwargs)
        self.animals.append(a)
        self.bump_spawn()
        return a

    # spatial queries ---------------------------------------------------------
    def build_index(self):
        idx = {}
        for a in self.animals:
            if a:
                idx.setdefault((type(a), a.pos), []).append(a)
        self._index = idx

    def nearest(self, pos, cls, radius):
        best = None
        best_d = None
        for r in range(radius + 1):
            for cell in ring(pos, r):
                for a in self._index.get((cls, cell), ()):
                    if a:
                        d = torus_distance(pos, a.pos)
                        if best is None or (d, a.aid) < (best_d, best.aid):
                            best, best_d = a, d
            if best is not None:
                return best
        return None

    def find_partner(self, animal):
        for cell in spiral(animal.pos, 3):
            for other in self._index.get((type(animal), cell), ()):
                if other is not animal and other and other.state in (MATE, WANDER, FORAGE) \
                        and other.energy >= other.mate_energy // 2:
                    return other
        return None

    def grass_at(self, pos):
        return self.grass.get(pos, 0)

    def eat_grass(self, pos, amount):
        have = self.grass.get(pos, 0)
        taken = min(have, amount)
        if pos in self.grass:
            self.grass[pos] = have - taken
        return taken

    def best_grass_near(self, pos, radius):
        best = None
        best_key = None
        for cell in spiral(pos, radius):
            g = self.grass.get(cell, 0)
            if g >= 2:
                key = (-g, torus_distance(pos, cell), cell)
                if best_key is None or key < best_key:
                    best, best_key = cell, key
        return best

    def grow(self):
        for cell, amount in self.grass.items():
            if amount < 8 and self.rng.random() < 0.15:
                self.grass[cell] = amount + 1

    # main loop ----------------------------------------------------------------
    def step(self):
        self.t += 1
        self.grow()
        self.build_index()
        order = sorted([a for a in self.animals if a], key=lambda a: a.aid)  # zen: a generator in parentheses is a list (J47)
        for a in order:
            if a:
                a.tick(self, self.t)
                if a.pos in self.rocks:
                    # bounced off a rock: move back to a free neighbour
                    for dx, dy in NEIGHBORS8:
                        cand = wrap(a.pos[0] + dx, a.pos[1] + dy)
                        if cand not in self.rocks:
                            a.pos = cand
                            break
        self.animals = [a for a in self.animals if a]
        r, f = self.population()
        self.census.append((self.t, r, f, sum(self.grass.values())))

    def population(self):
        r = sum(1 for a in self.animals if isinstance(a, Rabbit))
        f = sum(1 for a in self.animals if isinstance(a, Fox))
        return r, f

    def run(self, ticks, on_tick=None):
        for _ in range(ticks):
            self.step()
            if on_tick is not None:
                on_tick(self)
            r, f = self.population()
            if r == 0 and f == 0:
                break

    # persistence ---------------------------------------------------------------
    def to_dict(self):
        version, internal, gauss = self.rng.getstate()
        return {
            "seed": self.seed, "t": self.t,
            "rng": [version, list(internal), gauss],
            "grass": [[x, y, g] for (x, y), g in self.grass.items()],
            "rocks": sorted(list(r) for r in self.rocks),
            "animals": [a.to_dict() for a in self.animals],
            "births": self.births,
            "deaths": [[s, c, n] for (s, c), n in sorted(self.deaths.items())],
            "kills": [list(k) for k in self.kill_log],
            "escapes": self.escapes,
            "census": [list(c) for c in self.census],
            "spawned": self.spawned(),
        }

    @classmethod
    def from_dict(cls, d):
        w = cls(d["seed"])
        w.t = d["t"]
        version, internal, gauss = d["rng"]
        w.rng.setstate((version, tuple(internal), gauss))
        w.grass = {(x, y): g for x, y, g in d["grass"]}
        w.rocks = {tuple(r) for r in d["rocks"]}
        w.animals = [Animal.from_dict(ad) if ad["species"] != "fox" else Fox.from_dict(ad)
                     for ad in d["animals"]]
        w.births = dict(d["births"])
        w.deaths = {(s, c): n for s, c, n in d["deaths"]}
        w.kill_log = [tuple(k) for k in d["kills"]]
        w.escapes = d["escapes"]
        w.census = [tuple(c) for c in d["census"]]
        w.bump_spawn(d["spawned"])
        return w

    def fingerprint(self):
        h = 0
        for a in sorted(self.animals, key=lambda a: a.aid):
            for part in (a.aid, a.pos[0], a.pos[1], a.energy, a.age):
                h = (h * 1000003 + part) % 2147483647
        for (x, y), g in sorted(self.grass.items()):
            h = (h * 31 + x * 7 + y * 13 + g) % 2147483647
        return h

    def render(self):
        rows = []
        cells = {}
        for a in self.animals:
            cells[a.pos] = a.glyph if cells.get(a.pos) != "F" else "F"
        for y in range(HEIGHT):
            row = []
            for x in range(WIDTH):
                p = (x, y)
                if p in cells:
                    row.append(cells[p])
                elif p in self.rocks:
                    row.append("#")
                else:
                    g = self.grass[p]
                    row.append(" .,:;"[min(4, g // 2)])
            rows.append("".join(row))
        return "\n".join(rows)


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def stdev(values):
    values = list(values)
    if len(values) < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))


def median(values):
    s = sorted(values)
    n = len(s)
    if n == 0:
        return 0
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2


def correlation(xs, ys):
    xs, ys = list(xs), list(ys)
    mx, my = mean(xs), mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den if den else 0.0


def histogram(values, buckets, lo, hi):
    counts = [0] * buckets
    width = (hi - lo) / buckets
    for v in values:
        i = int((v - lo) / width)
        counts[max(0, min(buckets - 1, i))] += 1
    return counts


def summarize(*series, **names):
    """Return (name, mean, min, max) for each series; names come from kwargs
    by position key 's0', 's1', ..."""
    out = []
    for i, s in enumerate(series):
        label = names.get(f"s{i}", f"series{i}")
        out.append((label, round(mean(s), 2), min(s), max(s)))
    return out


def peaks(values):
    """Indices of local maxima (simple, strict)."""
    result = []
    for i, (a, b, c) in enumerate(zip(values, values[1:], values[2:]), 1):
        if b > a and b >= c:
            result.append(i)
    return result


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    global _animal_ids
    tmp = os.getenv("TMPDIR") or "/tmp"  # zen: no os.environ (J47)
    random.seed(SEED)
    _animal_ids = 0

    # quick sanity checks on helpers
    assert len(list(ring((5, 5), 0))) == 1
    assert len(list(ring((5, 5), 2))) == 16
    assert len(set(spiral((0, 0), 2))) == 25
    assert list(pairwise([1, 2, 3])) == [(1, 2), (2, 3)]
    assert [round(x, 2) for x in running_mean([2, 4, 6])] == [2.0, 3.0, 4.0]
    first, *middle, last = [3, 1, 4, 1, 5, 9, 2, 6]
    print("unpack:", first, middle, last)
    head, *_ = "fox rabbit grass".split()
    print("head:", head)

    bump, value, reset = make_counter(10)
    bump()
    bump(5)
    print("counter:", value(), "reset returned", reset(), "now", value())

    # equality, hashing, ordering
    r1 = Rabbit((1, 1), 20, aid=1000)
    r2 = Rabbit((9, 9), 30, aid=1000)
    r3 = Rabbit((1, 1), 10, aid=1001)
    print("eq:", r1 == r2, r1 == r3, "set size:", len({r1, r2, r3}))
    print("lt:", r3 < r1, "sorted:", [a.aid for a in sorted([r1, r3])])
    print("repr:", repr(r3))
    print("str:", str(r3))
    _animal_ids = 0

    world = World(SEED)
    world.populate(rabbits=70, foxes=9)
    print("initial population (rabbits, foxes):", world.population())
    print("rocks:", len(world.rocks), "grass total:", sum(world.grass.values()))

    push_r, report_r = make_tracker()
    push_f, report_f = make_tracker()
    extinct_at = {}

    def watch(w):
        r, f = w.population()
        push_r(r)
        push_f(f)
        for name, n in zip(("rabbit", "fox"), (r, f)):
            if n == 0 and name not in extinct_at:
                extinct_at[name] = w.t

    half = TICKS // 2
    world.run(half, on_tick=watch)

    # checkpoint
    path = os.path.join(tmp, "ecosystem_checkpoint.json")
    with open(path, "w") as fh:
        json.dump(world.to_dict(), fh)
    with open(path) as fh:
        restored = World.from_dict(json.load(fh))
    os.remove(path)
    print("checkpoint at t =", world.t, "fingerprints equal:",
          restored.fingerprint() == world.fingerprint())

    # continue both; they must stay in lock step
    saved_ids = _animal_ids
    world.run(TICKS - half, on_tick=watch)
    end_ids = _animal_ids
    _animal_ids = saved_ids
    restored.run(TICKS - half)
    same = restored.fingerprint() == world.fingerprint() and _animal_ids == end_ids
    print("continued runs identical:", same)
    assert same

    print("--- final map ---")
    print(world.render())

    # statistics ---------------------------------------------------------------
    ticks, rabbits, foxes, grass = zip(*world.census)
    print("ticks simulated:", len(ticks), "last tick:", ticks[-1])
    for label, m, lo, hi in summarize(rabbits, foxes, grass, s0="rabbits", s1="foxes", s2="grass"):
        print(f"  {label:<8} mean={m:>8.2f} min={lo:>5} max={hi:>5}")
    print("rabbit stdev: %.3f  median: %s" % (stdev(rabbits), median(rabbits)))
    print("fox stdev: %.3f  median: %s" % (stdev(foxes), median(foxes)))
    print("corr(rabbits, foxes): %.4f" % correlation(rabbits, foxes))
    lag = 10
    print("corr(rabbits, foxes+%d): %.4f" % (lag, correlation(rabbits[:-lag], foxes[lag:])))
    print("rabbit peaks:", peaks(list(rabbits))[:8])
    smooth = list(running_mean(rabbits))
    print("rabbit running mean at 50/100/end: %.2f %.2f %.2f" % (smooth[49], smooth[99], smooth[-1]))
    deltas = [b - a for a, b in pairwise(rabbits)]
    print("largest rabbit rise/fall:", max(deltas), min(deltas))
    blocks = [round(mean(c), 1) for c in chunked(list(foxes), 40)]
    print("fox mean per 40 ticks:", blocks)

    print("trackers:", report_r(), report_f())
    print("extinctions:", extinct_at if extinct_at else "none")
    print("births:", dict(sorted(world.births.items())))
    print("deaths:")
    for (species, cause), n in sorted(world.deaths.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {species:>6} {cause:<8} {n:>4}")
    print("kills:", len(world.kill_log), "escapes:", world.escapes)
    if world.kill_log:
        first_kill, *_, last_kill = world.kill_log
        print("first kill:", first_kill, "last kill:", last_kill)

    # who killed the most
    per_fox = {}
    for _, fox_id, _ in world.kill_log:
        per_fox[fox_id] = per_fox.get(fox_id, 0) + 1
    top = sorted(per_fox.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    print("top hunters:", top)

    # survivors
    alive = sorted(world.animals, key=lambda a: (a.species, a.aid))
    gens = {}
    for a in alive:
        key = (a.species, a.generation)
        gens[key] = gens.get(key, 0) + 1
    print("generations alive:", sorted(gens.items())[:10])
    states = {}
    for a in alive:
        states[a.state] = states.get(a.state, 0) + 1
    print("states:", dict(sorted(states.items())))
    rabbits_alive = [a for a in alive if isinstance(a, Rabbit)]
    if rabbits_alive:
        speeds = [a.traits["speed"] for a in rabbits_alive]
        cautions = [a.traits["caution"] for a in rabbits_alive]
        print("rabbit traits: speed %.3f±%.3f caution %.3f±%.3f" %
              (mean(speeds), stdev(speeds), mean(cautions), stdev(cautions)))
        print("speed histogram:", histogram(speeds, 5, 0.8, 1.4))
        strongest = max(rabbits_alive)
        weakest = min(rabbits_alive)
        print("strongest rabbit:", strongest, "weakest:", weakest)
    transitions = {}
    for a in alive:
        for _, old, new in a.history:
            transitions[(old, new)] = transitions.get((old, new), 0) + 1
    common = sorted(transitions.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    print("common transitions:", common)
    print("logged calls:", dict(sorted(CALLS.items())))
    oldest = max(alive, key=lambda a: (a.age, a.aid)) if alive else None
    print("oldest:", repr(oldest))

    print("=== summary ===")
    print("final population:", world.population())
    print("spawned total:", world.spawned())
    print("grass total:", sum(world.grass.values()))
    print("fingerprint:", world.fingerprint())
    print("checkpoint file removed:", not os.path.exists(path))
    print("ok")


if __name__ == "__main__":
    main()
