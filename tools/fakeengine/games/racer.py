# Spline racer: a closed Catmull-Rom track, eight cars with racing lines, slipstream, tyres, pit stops and lap tables.
import math
import random

LAPS = 5
SAMPLES = 24
POINTS = [(0, 0), (60, -8), (130, 5), (165, 45), (150, 95), (100, 100), (82, 140), (120, 180), (90, 215), (20, 205),
          (-30, 160), (-12, 110), (-55, 75), (-50, 20)]
COMPOUNDS = {"soft": (1.08, 0.0042), "medium": (1.0, 0.0026), "hard": (0.95, 0.0015)}
TEAMS = ["Aster", "Borealis", "Corvid", "Dune"]


def catmull(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (3 * b - a - 3 * c + d) * t3)
                 for a, b, c, d in zip(p0, p1, p2, p3))


def lap_time(seconds):
    minutes, rest = divmod(seconds, 60.0)
    return "%d:%06.3f" % (int(minutes), rest)


class Track:
    def __init__(self, points):
        n = len(points)
        self.samples = []
        for i in range(n):
            quad = [points[(i + k - 1) % n] for k in range(4)]
            for s in range(SAMPLES):
                self.samples.append(catmull(quad[0], quad[1], quad[2], quad[3], s / SAMPLES))
        self.lengths = [0.0]
        for a, b in zip(self.samples, self.samples[1:] + self.samples[:1]):
            self.lengths.append(self.lengths[-1] + math.dist(a, b))
        self.length = self.lengths[-1]
        self.headings = []
        for i, (x, y) in enumerate(self.samples):
            nx, ny = self.samples[(i + 1) % len(self.samples)]
            self.headings.append(math.atan2(ny - y, nx - x))
        self.curvature = [self.turn(i) for i in range(len(self.samples))]
        self.limits = self.braking_limits()

    def turn(self, i):
        count = len(self.samples)
        delta = self.headings[(i + 2) % count] - self.headings[(i - 2) % count]
        delta = (delta + math.pi) % math.tau - math.pi
        span = math.dist(self.samples[(i - 2) % count], self.samples[(i + 2) % count])
        return delta / max(span, 1e-6)

    def braking_limits(self):
        limits = [min(62.0, math.sqrt(26.0 / max(abs(k), 1e-4))) for k in self.curvature]
        count = len(limits)
        for _ in range(2):
            for i in range(count - 1, -1, -1):
                gap = math.dist(self.samples[i], self.samples[(i + 1) % count])
                limits[i] = min(limits[i], math.sqrt(limits[(i + 1) % count] ** 2 + 2 * 30.0 * gap))
        return limits

    def index_at(self, distance):
        distance %= self.length
        lo, hi = 0, len(self.samples) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.lengths[mid] <= distance:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def position(self, distance, offset):
        i = self.index_at(distance)
        j = (i + 1) % len(self.samples)
        span = self.lengths[i + 1] - self.lengths[i]
        f = (distance % self.length - self.lengths[i]) / span if span else 0.0
        (ax, ay), (bx, by) = self.samples[i], self.samples[j]
        heading = self.headings[i]
        return (ax + (bx - ax) * f - math.sin(heading) * offset, ay + (by - ay) * f + math.cos(heading) * offset)


class Car:
    def __init__(self, number, team, skill):
        self.number = number
        self.team = team
        self.skill = skill
        self.distance = -number * 3.0
        self.offset = (number % 2) * 2.0 - 1.0
        self.speed = 0.0
        self.lap = 0
        self.tyre = "medium"
        self.wear = 0.0
        self.lap_started = 0.0
        self.times = []
        self.pit = 0.0
        self.stops = 0
        self.finished = None

    def grip(self):
        base, _ = COMPOUNDS[self.tyre]
        return base * (1.0 - 0.35 * self.wear ** 2)

    def drive(self, track, throttle_bias, slipstream, dt, rng):
        if self.pit > 0:
            self.pit -= dt
            self.speed = 0.0
            return
        i = track.index_at(self.distance + self.speed * 0.25)
        target = track.limits[i] * self.grip() * self.skill * (1.0 + 0.06 * slipstream) + throttle_bias
        if self.speed < target:
            self.speed = min(target, self.speed + (18.0 - self.speed * 0.2) * dt)
        else:
            self.speed = max(target, self.speed - 34.0 * dt)
        if rng.random() < 0.0004:
            self.speed *= 0.55
        wanted = -math.copysign(min(3.0, abs(track.curvature[i]) * 60), track.curvature[i])
        self.offset += max(-dt * 3, min(dt * 3, wanted - self.offset))
        self.distance += self.speed * dt
        self.wear = min(1.0, self.wear + COMPOUNDS[self.tyre][1] * dt * (0.5 + abs(track.curvature[i]) * 12))


class Race:
    def __init__(self, track, rng, number):
        self.track = track
        self.number = number
        self.time = 0.0
        self.cars = [Car(n, TEAMS[n % len(TEAMS)], 0.93 + rng.random() * 0.08) for n in range(8)]
        for car in self.cars:
            car.tyre = rng.choice(list(COMPOUNDS))
        self.order = list(self.cars)
        self.fastest = (float("inf"), None)

    def step(self, dt, player_bias, rng):
        self.time += dt
        ordered = sorted(self.cars, key=lambda c: -c.distance)
        ahead_of = {car.number: leader for leader, car in zip(ordered, ordered[1:])}
        for car in self.cars:
            if car.finished is not None:
                continue
            leader = ahead_of.get(car.number)
            slip = max(0.0, 1.0 - (leader.distance - car.distance) / 18.0) if leader else 0.0
            car.drive(self.track, player_bias if car.number == 0 else 0.0, slip, dt, rng)
            laps = int(car.distance // self.track.length)
            if laps > car.lap and car.distance > 0:
                car.lap = laps
                split = self.time - car.lap_started
                car.lap_started = self.time
                car.times.append(split)
                if split < self.fastest[0]:
                    self.fastest = (split, car.number)
                if car.lap >= LAPS:
                    car.finished = self.time
                elif car.wear > 0.45 and car.lap < LAPS - 1:
                    car.pit = 3.0 + rng.random()
                    car.wear = 0.0
                    car.stops += 1
                    car.tyre = "soft" if car.lap >= LAPS - 2 else "hard"
        self.order = sorted(self.cars, key=lambda c: (c.finished if c.finished is not None else math.inf, -c.distance))

    def over(self):
        return all(c.finished is not None for c in self.cars) or self.time > 400.0


class Game(Node):
    def _ready(self):
        self.rng = random.Random(31337)
        self.track = Track(POINTS)
        self.points = {team: 0 for team in TEAMS}
        self.history = []
        self.records = []
        self.race = Race(self.track, self.rng, 1)
        self.camera = (0.0, 0.0)
        self.bias = 0.0

    def controls(self, dt):
        if keyboard_check(KEY_W):
            self.bias = min(4.0, self.bias + 3.0 * dt)
        elif keyboard_check(KEY_S):
            self.bias = max(-8.0, self.bias - 12.0 * dt)
        else:
            self.bias *= 0.98
        if keyboard_check_pressed(KEY_P):
            me = self.race.cars[0]
            me.pit = 3.5
            me.wear = 0.0

    def finish(self):
        scores = [10, 8, 6, 5, 4, 3, 2, 1]
        for car, points in zip(self.race.order, scores):
            self.points[car.team] += points
        winner = self.race.order[0]
        best, who = self.race.fastest
        self.history.append((self.race.number, winner.team, winner.number, lap_time(best) if who is not None else "-"))
        self.history = self.history[-10:]
        if who is not None:
            self.records.append((round(best, 3), who, self.race.number))
            self.records = sorted(self.records)[:5]
        self.race = Race(self.track, self.rng, self.race.number + 1)

    def minimap(self):
        xs, ys = zip(*self.track.samples)
        left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
        grid = [[" "] * 40 for _ in range(16)]

        def plot(x, y, ch):
            col = int((x - left) / (right - left + 1e-9) * 39)
            row = int((y - top) / (bottom - top + 1e-9) * 15)
            if 0 <= row < 16 and 0 <= col < 40:
                grid[row][col] = ch

        for x, y in self.track.samples[::4]:
            plot(x, y, ".")
        for car in reversed(self.race.order):
            x, y = self.track.position(car.distance, car.offset)
            plot(x, y, str(car.number))
        return ["".join(row) for row in grid]

    def _process(self, delta):
        self.controls(delta)
        self.race.step(delta * 3, self.bias, self.rng)
        me = self.race.cars[0]
        tx, ty = self.track.position(me.distance + 12.0, 0.0)
        cx, cy = self.camera
        k = 1.0 - math.exp(-delta * 4.0)
        self.camera = (cx + (tx - cx) * k, cy + (ty - cy) * k)
        self.heading = math.degrees(math.atan2(ty - cy, tx - cx))
        self.gap = math.fsum(abs(c.distance - me.distance) for c in self.race.cars) / len(self.race.cars)
        if self.race.over():
            self.finish()
        leader = self.race.order[0]
        hud_text(10, 10, f"race {self.race.number} lap {min(LAPS, leader.lap + 1)}/{LAPS} {lap_time(self.race.time)}")
        for pos, car in enumerate(self.race.order[:5], 1):
            last = lap_time(car.times[-1]) if car.times else "--"
            hud_text(10, 10 + pos * 16, f"{pos}. {car.team[:3].upper()}{car.number} {last:>9} {car.tyre[0]} {car.wear:4.0%}")
        if frame_count() % 120 == 0:
            self.map = self.minimap()
            for i, row in enumerate(self.map):
                hud_text(400, 10 + i * 10, row)
            self.table = sorted(self.points.items(), key=lambda kv: (-kv[1], kv[0]))
