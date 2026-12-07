# Turn-based roguelike: generated rooms and corridors, A* over a hand-written heap, items as dicts, field of view.
import math
import random

WIDTH, HEIGHT = 48, 32
WALL, FLOOR, DOOR, STAIRS = "#", ".", "+", ">"
DIRS = {"n": (0, -1), "s": (0, 1), "w": (-1, 0), "e": (1, 0)}
ITEMS = {
    "potion": {"heal": 8, "weight": 1, "value": 20, "glyph": "!"},
    "elixir": {"heal": 20, "weight": 2, "value": 60, "glyph": "!"},
    "dagger": {"attack": 2, "weight": 3, "value": 15, "glyph": "/"},
    "sword": {"attack": 5, "weight": 7, "value": 80, "glyph": "/"},
    "leather": {"defence": 1, "weight": 6, "value": 25, "glyph": "["},
    "plate": {"defence": 4, "weight": 20, "value": 150, "glyph": "["},
    "gold": {"weight": 0, "value": 1, "glyph": "$"},
}
MONSTERS = [
    ("rat", {"hp": 4, "attack": 2, "xp": 3, "sight": 5}),
    ("goblin", {"hp": 8, "attack": 3, "xp": 8, "sight": 7}),
    ("orc", {"hp": 15, "attack": 5, "xp": 20, "sight": 6}),
    ("troll", {"hp": 30, "attack": 8, "xp": 60, "sight": 5}),
]


class Heap:
    def __init__(self):
        self.data = []

    def __len__(self):
        return len(self.data)

    def push(self, item):
        data = self.data
        data.append(item)
        i = len(data) - 1
        while i > 0:
            parent = (i - 1) >> 1
            if data[parent] <= data[i]:
                break
            data[parent], data[i] = data[i], data[parent]
            i = parent

    def pop(self):
        data = self.data
        top = data[0]
        last = data.pop()
        if data:
            data[0] = last
            i, n = 0, len(data)
            while True:
                left, right = 2 * i + 1, 2 * i + 2
                best = i
                if left < n and data[left] < data[best]:
                    best = left
                if right < n and data[right] < data[best]:
                    best = right
                if best == i:
                    break
                data[best], data[i] = data[i], data[best]
                i = best
        return top


class Room:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h

    def center(self):
        return (self.x + self.w // 2, self.y + self.h // 2)

    def intersects(self, other, margin=1):
        return not (self.x + self.w + margin <= other.x or other.x + other.w + margin <= self.x or
                    self.y + self.h + margin <= other.y or other.y + other.h + margin <= self.y)

    def cells(self):
        for yy in range(self.y, self.y + self.h):
            for xx in range(self.x, self.x + self.w):
                yield (xx, yy)


class Dungeon:
    def __init__(self, rng, depth):
        self.cells = [[WALL] * WIDTH for _ in range(HEIGHT)]
        self.rooms = []
        self.items = {}
        self.depth = depth
        for _ in range(60):
            w, h = rng.randint(4, 9), rng.randint(3, 7)
            room = Room(rng.randint(1, WIDTH - w - 2), rng.randint(1, HEIGHT - h - 2), w, h)
            if any(room.intersects(other) for other in self.rooms):
                continue
            for x, y in room.cells():
                self.cells[y][x] = FLOOR
            if self.rooms:
                self.corridor(self.rooms[-1].center(), room.center(), rng)
            self.rooms.append(room)
            if len(self.rooms) >= 9:
                break
        sx, sy = self.rooms[-1].center()
        self.cells[sy][sx] = STAIRS
        kinds = list(ITEMS)
        weights = [6, 2, 3, 1 + depth // 3, 3, depth // 4, 8]
        bag = [kind for kind, n in zip(kinds, weights) for _ in range(n)]
        for room in self.rooms[1:]:
            for _ in range(rng.randint(0, 2)):
                spot = (rng.randrange(room.x, room.x + room.w), rng.randrange(room.y, room.y + room.h))
                kind = rng.choice(bag)
                item = dict(ITEMS[kind], kind=kind, count=rng.randint(5, 40) if kind == "gold" else 1)
                self.items.setdefault(spot, []).append(item)

    def corridor(self, a, b, rng):
        (x, y), (tx, ty) = a, b
        horizontal = rng.random() < 0.5
        while (x, y) != (tx, ty):
            if (horizontal and x != tx) or y == ty:
                x += 1 if tx > x else -1
            else:
                y += 1 if ty > y else -1
            if self.cells[y][x] == WALL:
                self.cells[y][x] = FLOOR

    def walkable(self, pos):
        x, y = pos
        return 0 <= x < WIDTH and 0 <= y < HEIGHT and self.cells[y][x] != WALL

    def neighbours(self, pos):
        x, y = pos
        for dx, dy in DIRS.values():
            cell = (x + dx, y + dy)
            if self.walkable(cell):
                yield cell

    def path(self, start, goal, blocked=()):
        frontier = Heap()
        frontier.push((0, 0, start))
        came = {start: None}
        cost = {start: 0}
        order = 0
        while len(frontier):
            _, _, current = frontier.pop()
            if current == goal:
                steps = []
                while current != start:
                    steps.append(current)
                    current = came[current]
                return steps[::-1]
            for nxt in self.neighbours(current):
                if nxt in blocked and nxt != goal:
                    continue
                new_cost = cost[current] + 1
                if nxt not in cost or new_cost < cost[nxt]:
                    cost[nxt] = new_cost
                    came[nxt] = current
                    order += 1
                    h = abs(nxt[0] - goal[0]) + abs(nxt[1] - goal[1])
                    frontier.push((new_cost + h, order, nxt))
        return []

    def line_of_sight(self, a, b):
        (x0, y0), (x1, y1) = a, b
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while (x0, y0) != (x1, y1):
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy
            if self.cells[y0][x0] == WALL:
                return False
        return True


class Actor:
    def __init__(self, name, pos, hp, attack, defence=0):
        self.name = name
        self.pos = pos
        self.hp = self.max_hp = hp
        self.attack = attack
        self.defence = defence

    def strike(self, other, rng):
        damage = max(0, rng.randint(1, self.attack) - other.defence)
        other.hp -= damage
        return damage

    def __str__(self):
        return f"{self.name}({self.hp}/{self.max_hp})"


class Monster(Actor):
    def __init__(self, kind, stats, pos, depth):
        super().__init__(kind, pos, stats["hp"] + depth, stats["attack"] + depth // 3)
        self.xp = stats["xp"]
        self.sight = stats["sight"]
        self.alert = 0
        self.last_seen = None


class Player(Actor):
    capacity = 60

    def __init__(self, pos):
        super().__init__("hero", pos, 40, 6, 1)
        self.xp = 0
        self.level = 1
        self.gold = 0
        self.inventory = []
        self.weapon = None
        self.armour = None

    def weight(self):
        return sum(item["weight"] * item["count"] for item in self.inventory)

    def gain(self, xp):
        self.xp += xp
        while self.xp >= self.level * 30:
            self.xp -= self.level * 30
            self.level += 1
            self.max_hp += 6
            self.hp = self.max_hp
            self.attack += 1

    def take(self, item):
        if item["kind"] == "gold":
            self.gold += item["count"]
            return True
        if self.weight() + item["weight"] > self.capacity:
            self.inventory.sort(key=lambda it: it["value"] / max(1, it["weight"]))
            if not self.inventory or self.inventory[0]["value"] >= item["value"]:
                return False
            self.inventory.pop(0)
        self.inventory.append(item)
        self.equip()
        return True

    def equip(self):
        weapons = [i for i in self.inventory if "attack" in i]
        armours = [i for i in self.inventory if "defence" in i]
        self.weapon = max(weapons, key=lambda i: i["attack"], default=None)
        self.armour = max(armours, key=lambda i: i["defence"], default=None)

    def power(self):
        return self.attack + (self.weapon or {}).get("attack", 0)

    def drink(self):
        potions = sorted([i for i in self.inventory if "heal" in i], key=lambda i: i["heal"])
        if not potions:
            return False
        missing = self.max_hp - self.hp
        enough = [p for p in potions if p["heal"] >= missing]
        chosen = enough[0] if enough else potions[-1]
        self.hp = min(self.max_hp, self.hp + chosen["heal"])
        self.inventory.remove(chosen)
        return True


class Game(Node):
    def _ready(self):
        self.rng = random.Random(4242)
        self.messages = []
        self.deaths = []
        self.kills = {name: 0 for name, _ in MONSTERS}
        self.restart()

    def restart(self):
        self.depth = 0
        self.turn = 0
        self.player = Player((0, 0))
        self.descend()

    def descend(self):
        self.depth += 1
        self.dungeon = Dungeon(self.rng, self.depth)
        self.player.pos = self.dungeon.rooms[0].center()
        self.seen = set()
        self.monsters = []
        for room in self.dungeon.rooms[1:]:
            for _ in range(self.rng.randint(0, 1 + self.depth // 3)):
                name, stats = MONSTERS[min(len(MONSTERS) - 1, int(self.rng.random() * (1 + self.depth / 2)))]
                spot = self.rng.choice(list(room.cells()))
                if not any(m.pos == spot for m in self.monsters):
                    self.monsters.append(Monster(name, stats, spot, self.depth))
        self.route = []
        self.say(f"You reach depth {self.depth}.")

    def say(self, text):
        self.messages.append(f"[{self.turn:05d}] {text}")
        self.messages = self.messages[-12:]

    def look(self):
        px, py = self.player.pos
        for y in range(max(0, py - 6), min(HEIGHT, py + 7)):
            for x in range(max(0, px - 6), min(WIDTH, px + 7)):
                if (x, y) not in self.seen and (x - px) ** 2 + (y - py) ** 2 <= 36:
                    if self.dungeon.line_of_sight((px, py), (x, y)):
                        self.seen.add((x, y))

    def monster_at(self, pos):
        for m in self.monsters:
            if m.pos == pos:
                return m
        return None

    def choose_step(self):
        for key, name in ((KEY_W, "n"), (KEY_S, "s"), (KEY_A, "w"), (KEY_D, "e")):
            if keyboard_check_pressed(key):
                dx, dy = DIRS[name]
                self.route = []
                return (self.player.pos[0] + dx, self.player.pos[1] + dy)
        if not self.route:
            wanted = [p for p, items in self.dungeon.items.items() if p in self.seen and items]
            foes = [m.pos for m in self.monsters if m.pos in self.seen]
            if foes and self.player.hp > self.player.max_hp // 3:
                wanted += foes
            if not wanted:
                stairs = self.dungeon.rooms[-1].center()
                wanted = [stairs]
            here = self.player.pos
            wanted.sort(key=lambda p: (abs(p[0] - here[0]) + abs(p[1] - here[1]), p))
            self.route = self.dungeon.path(here, wanted[0])[:6]
        return self.route.pop(0) if self.route else None

    def player_turn(self):
        player = self.player
        if player.hp < player.max_hp // 3 and player.drink():
            self.say("You drink a potion.")
            return
        target = self.choose_step()
        if target is None or not self.dungeon.walkable(target):
            return
        foe = self.monster_at(target)
        if foe:
            saved, player.attack = player.attack, player.power()
            damage = player.strike(foe, self.rng)
            player.attack = saved
            if foe.hp <= 0:
                self.monsters.remove(foe)
                self.kills[foe.name] += 1
                player.gain(foe.xp)
                self.say(f"You slay the {foe.name}!")
            else:
                self.say(f"You hit {foe} for {damage}.")
            self.route = []
            return
        player.pos = target
        items = self.dungeon.items.get(target)
        if items:
            left = [it for it in items if not player.take(it)]
            taken = len(items) - len(left)
            if left:
                self.dungeon.items[target] = left
            else:
                del self.dungeon.items[target]
            if taken:
                self.say("Picked up %d thing%s." % (taken, "" if taken == 1 else "s"))
        x, y = target
        if self.dungeon.cells[y][x] == STAIRS:
            self.descend()

    def monsters_turn(self):
        player = self.player
        occupied = {m.pos for m in self.monsters}
        for m in self.monsters:
            dist = abs(m.pos[0] - player.pos[0]) + abs(m.pos[1] - player.pos[1])
            if dist <= m.sight and self.dungeon.line_of_sight(m.pos, player.pos):
                m.alert = 8
                m.last_seen = player.pos
            if dist == 1:
                armour = (player.armour or {}).get("defence", 0)
                damage = max(0, self.rng.randint(1, m.attack) - player.defence - armour)
                player.hp -= damage
                if damage:
                    self.say(f"The {m.name} hits you ({damage}).")
                continue
            if m.alert > 0 and m.last_seen:
                m.alert -= 1
                path = self.dungeon.path(m.pos, m.last_seen, occupied)
                step = path[0] if path else None
            else:
                options = list(self.dungeon.neighbours(m.pos))
                step = self.rng.choice(options) if options and self.rng.random() < 0.3 else None
            if step and step not in occupied and step != player.pos:
                occupied.discard(m.pos)
                occupied.add(step)
                m.pos = step

    def screen(self):
        rows = []
        px, py = self.player.pos
        for y in range(max(0, py - 7), min(HEIGHT, py + 8)):
            row = []
            for x in range(max(0, px - 15), min(WIDTH, px + 16)):
                pos = (x, y)
                if pos == self.player.pos:
                    row.append("@")
                elif pos not in self.seen:
                    row.append(" ")
                else:
                    m = self.monster_at(pos)
                    items = self.dungeon.items.get(pos)
                    row.append(m.name[0] if m else items[-1]["glyph"] if items else self.dungeon.cells[y][x])
            rows.append("".join(row).rstrip())
        return rows

    def status(self):
        p = self.player
        counts = {}
        for item in p.inventory:
            counts[item["kind"]] = counts.get(item["kind"], 0) + 1
        bag = ", ".join(f"{k} x{v}" if v > 1 else k for k, v in sorted(counts.items()))
        return f"D{self.depth} L{p.level} HP {p.hp:3}/{p.max_hp:<3} ${p.gold:<5} [{bag}]"

    def _process(self, delta):
        if frame_count() % 2:
            self.bar = self.status()
            for i, row in enumerate(self.screen()):
                hud_text(0, i * 12, row)
            hud_text(0, 200, self.bar)
            return
        self.turn += 1
        self.player_turn()
        self.look()
        self.monsters_turn()
        if self.turn % 40 == 0 and self.player.hp < self.player.max_hp:
            self.player.hp += 1
        if self.player.hp <= 0 or self.turn > 1500:
            how = "slain" if self.player.hp <= 0 else "lost"
            self.deaths.append((how, self.depth, self.player.level, self.player.gold))
            self.deaths.sort(key=lambda d: (-d[1], -d[3], d[0]))
            self.deaths = self.deaths[:10]
            self.restart()
