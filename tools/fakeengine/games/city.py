# City builder: zones on a grid, power and water over the roads, citizens, a budget, fires, and a JSON save every 500 frames.
import json
import math
import random

SIZE = 36
SAVE_EVERY = 500
SAVE_FILE = "city_save.json"
DISTRICTS = ["São Bento", "Alfama", "Ribeira", "Boavista", "Graça", "Campanhã"]
SERVICES = ("power", "water")


class Building:
    kind = "empty"
    cost = 0
    upkeep = 0
    capacity = 0
    pollution = 0
    needs_road = True

    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.level = 1
        self.people = 0
        self.age = 0
        self.fire = 0
        self.power = False
        self.water = False

    def room(self):
        return self.capacity * self.level

    def tick(self, city):
        self.age += 1

    def happiness(self, city):
        return 0

    def to_dict(self):
        data = {"kind": self.kind}
        for key in ("x", "y", "level", "people", "age", "fire", "power", "water"):
            data[key] = getattr(self, key)
        return data

    def __repr__(self):
        return f"{self.kind}@{self.x},{self.y}:{self.level}/{self.people}"


class Road(Building):
    kind = "road"
    cost = 10
    upkeep = 1
    needs_road = False


class Home(Building):
    kind = "home"
    cost = 100
    capacity = 8

    def happiness(self, city):
        score = 50
        score += 15 if self.power else -25
        score += 15 if self.water else -20
        score += 8 * min(2, city.count_near(self, "park", 4))
        score -= city.pollution_at(self.x, self.y)
        score -= city.tax_rate * 2
        if city.count_near(self, "shop", 6):
            score += 10
        return max(0, min(100, score))

    def tick(self, city):
        super().tick(city)
        mood = self.happiness(city)
        if mood > 55 and self.people < self.room() and city.vacancies > 0:
            self.people += 1
            city.vacancies -= 1
        elif mood < 30 and self.people > 0:
            self.people -= 1
        if self.people == self.room() and mood > 75 and self.level < 3 and self.age > 40:
            self.level += 1
            self.age = 0


class Shop(Building):
    kind = "shop"
    cost = 150
    capacity = 6
    pollution = 3

    def tick(self, city):
        super().tick(city)
        wanted = city.population // max(1, city.totals.get("shop", 1) * 5)
        target = min(self.room(), wanted) if self.power else 0
        if self.people < target:
            self.people += 1
        elif self.people > target:
            self.people -= 1


class Factory(Shop):
    kind = "factory"
    cost = 300
    capacity = 20
    pollution = 18


class Park(Building):
    kind = "park"
    cost = 60
    upkeep = 3
    pollution = -8


class Plant(Building):
    kind = "plant"
    cost = 900
    upkeep = 40
    pollution = 25
    needs_road = False
    supplies = "power"
    output = 90


class Pump(Plant):
    kind = "pump"
    cost = 500
    upkeep = 20
    pollution = 0
    supplies = "water"
    output = 110


KINDS = {cls.kind: cls for cls in (Road, Home, Shop, Factory, Park, Plant, Pump)}


class City:
    def __init__(self, name):
        self.name = name
        self.grid = {}
        self.money = 20000
        self.tax_rate = 7
        self.month = 0
        self.population = 0
        self.vacancies = 0
        self.totals = {}
        self.smog = {}
        self.ledger = []
        self.burned = set()

    def neighbours(self, x, y):
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < SIZE and 0 <= ny < SIZE:
                yield (nx, ny)

    def place(self, kind, x, y, free=False):
        cls = KINDS[kind]
        if (x, y) in self.grid or (not free and self.money < cls.cost):
            return False
        if cls.needs_road and not any(isinstance(self.grid.get(p), Road) for p in self.neighbours(x, y)):
            return False
        self.grid[(x, y)] = cls(x, y)
        if not free:
            self.money -= cls.cost
        return True

    def bulldoze(self, x, y):
        old = self.grid.pop((x, y), None)
        if old is not None:
            self.money -= 5
        return old

    def count_near(self, building, kind, radius):
        found = 0
        for dx in range(-radius, radius + 1):
            span = radius - abs(dx)
            for dy in range(-span, span + 1):
                other = self.grid.get((building.x + dx, building.y + dy))
                if other is not None and other.kind == kind:
                    found += 1
        return found

    def spread_services(self):
        for b in self.grid.values():
            b.power = False
            b.water = False
        sources = sorted([b for b in self.grid.values() if isinstance(b, Plant)], key=lambda b: (b.y, b.x))
        for source in sources:
            service = source.supplies
            left = source.output
            queue = [(source.x, source.y)]
            seen = set(queue)
            head = 0
            while head < len(queue) and left > 0:
                x, y = queue[head]
                head += 1
                for cell in self.neighbours(x, y):
                    other = self.grid.get(cell)
                    if other is None or cell in seen:
                        continue
                    seen.add(cell)
                    if isinstance(other, Road):
                        queue.append(cell)
                    if not getattr(other, service) and left > 0:
                        setattr(other, service, True)
                        if not isinstance(other, Road):
                            left -= 1

    def spread_smog(self):
        smog = {}
        for (x, y), b in self.grid.items():
            if not b.pollution:
                continue
            for dx in range(-3, 4):
                for dy in range(-3, 4):
                    d = max(abs(dx), abs(dy))
                    amount = b.pollution // (d + 1)
                    if amount:
                        key = (x + dx) * 100 + y + dy
                        smog[key] = smog.get(key, 0) + amount
        self.smog = smog

    def pollution_at(self, x, y):
        return max(0, self.smog.get(x * 100 + y, 0) // 3)

    def month_end(self, rng):
        self.month += 1
        self.totals = {}
        for b in self.grid.values():
            self.totals[b.kind] = self.totals.get(b.kind, 0) + 1
        self.spread_services()
        self.spread_smog()
        homes = [b for b in self.grid.values() if b.kind == "home"]
        jobs = sum(b.people for b in self.grid.values() if isinstance(b, Shop))
        self.population = sum(h.people for h in homes)
        openings = sum(b.room() for b in self.grid.values() if isinstance(b, Shop))
        self.vacancies = max(3, openings - self.population // 2 + 5)
        for b in list(self.grid.values()):
            b.tick(self)
        taxes = (self.population + jobs) * self.tax_rate // 4
        upkeep = sum(b.upkeep for b in self.grid.values())
        self.money += taxes - upkeep
        self.ledger.append({"month": self.month, "taxes": taxes, "upkeep": upkeep, "people": self.population,
                            "jobs": jobs, "money": self.money})
        if len(self.ledger) > 24:
            del self.ledger[0]
        self.burn(rng)

    def burn(self, rng):
        burning = [b for b in self.grid.values() if b.fire > 0]
        if rng.random() < 0.08 and self.grid:
            victim = rng.choice(sorted(self.grid))
            if self.grid[victim].kind not in ("road", "park"):
                self.grid[victim].fire = 1
        for b in burning:
            b.fire += 1
            if rng.random() < 0.15:
                cells = [c for c in self.neighbours(b.x, b.y) if c in self.grid and self.grid[c].kind != "road"]
                if cells:
                    other = self.grid[rng.choice(cells)]
                    other.fire = max(other.fire, 1)
            if b.water and rng.random() < 0.5:
                b.fire = 0
            elif b.fire > 4:
                self.burned.add((b.x, b.y))
                del self.grid[(b.x, b.y)]

    def to_dict(self):
        return {"name": self.name, "money": self.money, "tax_rate": self.tax_rate, "month": self.month,
                "population": self.population, "vacancies": self.vacancies, "totals": self.totals,
                "ledger": self.ledger, "burned": sorted([list(p) for p in self.burned]),
                "smog": {str(k): v for k, v in self.smog.items()},
                "buildings": [b.to_dict() for b in self.grid.values()]}


def city_from_dict(data):
    city = City(data["name"])
    for key in ("money", "tax_rate", "month", "population", "vacancies", "totals", "ledger"):
        setattr(city, key, data[key])
    city.burned = {(x, y) for x, y in data["burned"]}
    city.smog = {int(k): v for k, v in data["smog"].items()}
    for saved in data["buildings"]:
        b = KINDS[saved["kind"]](saved["x"], saved["y"])
        for key, value in saved.items():
            if key != "kind":
                setattr(b, key, value)
        city.grid[(b.x, b.y)] = b
    return city


class Game(Node):
    def _ready(self):
        self.rng = random.Random(808)
        self.founded = 0
        self.history = []
        self.cursor = [SIZE // 2, SIZE // 2]
        self.saves = 0
        self.records_written = 0
        self.found_city()

    def found_city(self):
        name = DISTRICTS[self.founded % len(DISTRICTS)]
        self.founded += 1
        self.city = City(f"{name} {self.founded}")
        middle = SIZE // 2
        for i in range(4, SIZE - 4):
            self.city.place("road", i, middle, True)
            self.city.place("road", middle, i, True)
        self.city.place("plant", middle - 1, middle - 1, True)
        self.city.place("pump", middle + 1, middle + 1, True)

    def mayor(self):
        city = self.city
        totals = city.totals
        homes = totals.get("home", 0)
        wishes = []
        if homes < 6 or (city.population > homes * 5 and city.vacancies > 0):
            wishes.append("home")
        if totals.get("shop", 0) * 6 < homes:
            wishes.append("shop")
        if totals.get("factory", 0) * 14 < homes:
            wishes.append("factory")
        if totals.get("park", 0) * 9 < homes:
            wishes.append("park")
        unpowered = sum(1 for b in city.grid.values() if b.kind == "home" and not b.power)
        if unpowered > 8 and city.money > 2000:
            wishes.append("plant")
        wishes.append(self.rng.choice(["road", "road", "home"]))
        roads = [p for p, b in city.grid.items() if b.kind == "road"]
        for kind in wishes:
            for _ in range(12):
                x, y = self.rng.choice(roads)
                cell = self.rng.choice(list(city.neighbours(x, y)))
                if kind == "road":
                    beyond = (2 * cell[0] - x, 2 * cell[1] - y)
                    if sum(1 for c in city.neighbours(cell[0], cell[1]) if c in city.grid) > 1:
                        continue
                    if city.place(kind, cell[0], cell[1]) and 0 <= beyond[0] < SIZE and 0 <= beyond[1] < SIZE:
                        city.place(kind, beyond[0], beyond[1])
                        break
                elif city.place(kind, cell[0], cell[1]):
                    break
        if city.money < 0:
            city.tax_rate = min(15, city.tax_rate + 1)
        elif city.money > 30000:
            city.tax_rate = max(3, city.tax_rate - 1)

    def controls(self):
        moves = {KEY_A: (-1, 0), KEY_D: (1, 0), KEY_W: (0, -1), KEY_S: (0, 1)}
        for key, (dx, dy) in moves.items():
            if keyboard_check(key):
                self.cursor = [(self.cursor[0] + dx) % SIZE, (self.cursor[1] + dy) % SIZE]
        x, y = self.cursor
        if keyboard_check_pressed(KEY_B):
            self.city.bulldoze(x, y)
        for key, kind in ((KEY_R, "road"), (KEY_H, "home"), (KEY_C, "shop"), (KEY_P, "park")):
            if keyboard_check_pressed(key):
                self.city.place(kind, x, y)

    def save_and_load(self):
        data = self.city.to_dict()
        text = json.dumps(data, indent=1 if self.saves % 3 == 0 else None)
        with open(SAVE_FILE, "w") as f:
            f.write(text)
        with open(SAVE_FILE) as f:
            loaded = json.loads(f.read())
        city = city_from_dict(loaded)
        again = json.dumps(city.to_dict())
        assert again == json.dumps(data), "the save does not round-trip"
        assert sorted(city.grid) == sorted(self.city.grid)
        self.city = city
        self.saves += 1
        # strings are bytes in zenpy, so nothing here counts characters of the non-ASCII names
        self.records_written += len(loaded["buildings"]) + len(loaded["ledger"])
        self.checksum = sum((i % 31 + 1) * (b["x"] * SIZE + b["y"] + b["people"] * 7 + b["level"])
                            for i, b in enumerate(loaded["buildings"])) % 1000003

    def picture(self):
        glyph = {"road": "+", "home": "h", "shop": "s", "factory": "F", "park": "p", "plant": "P", "pump": "W"}
        rows = []
        for y in range(SIZE):
            row = []
            for x in range(SIZE):
                b = self.city.grid.get((x, y))
                if b is None:
                    row.append("x" if (x, y) in self.city.burned else ".")
                elif b.fire:
                    row.append("*")
                else:
                    row.append(glyph[b.kind].upper() if b.level > 1 else glyph[b.kind])
            rows.append("".join(row))
        return rows

    def _process(self, delta):
        self.controls()
        frame = frame_count()
        if frame % 10 == 0:
            self.city.month_end(self.rng)
            self.mayor()
        if frame % SAVE_EVERY == 0:
            self.save_and_load()
        city = self.city
        if city.month >= 600 or city.money < -3000:
            self.history.append((city.name, city.month, city.population, city.money))
            self.history = sorted(self.history, key=lambda h: (-h[2], h[0]))[:8]
            self.found_city()
            city = self.city
        if frame % 100 == 0:
            self.view = self.picture()
            for i, row in enumerate(self.view[::2]):
                hud_text(600, 10 + i * 12, row)
        last = city.ledger[-1] if city.ledger else {"taxes": 0, "upkeep": 0}
        hud_text(10, 10, f"{city.name:<16} m{city.month:>4} pop {city.population:>5} ${city.money:>7,}")
        hud_text(10, 26, f"tax {city.tax_rate:2d}% +{last['taxes']} -{last['upkeep']} saves {self.saves}")
