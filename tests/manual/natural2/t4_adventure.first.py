"""Text adventure on a tile map with a state machine and events."""
from collections import deque

MAP = """
##########
#@..#...K#
#.#.#.##.#
#.#...#..#
#.####.#.#
#...g..#D#
###.##.#.#
#T..#g...E
##########
"""

STATES = ("explore", "fight", "won", "lost")
DIRS = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}


def make_rng(seed):
    state = seed

    def rand(n):
        nonlocal state
        state = (state * 75 + 74) % 65537
        return state % n

    return rand


class EventBus:
    def __init__(self):
        self.handlers = {}
        self.queue = deque()

    def on(self, name):
        def register(fn):
            self.handlers.setdefault(name, []).append(fn)
            return fn
        return register

    def emit(self, name, **data):
        self.queue.append((name, data))

    def dispatch(self):
        count = 0
        while self.queue:
            name, data = self.queue.popleft()
            for handler in self.handlers.get(name, []):
                handler(**data)
                count += 1
        return count


class Entity:
    def __init__(self, x, y, hp, attack):
        self.x, self.y = x, y
        self.hp = hp
        self.attack = attack

    @property
    def pos(self):
        return (self.x, self.y)

    @property
    def alive(self):
        return self.hp > 0


class Hero(Entity):
    def __init__(self, x, y):
        super().__init__(x, y, hp=30, attack=6)
        self.inventory = []
        self.gold = 0
        self.steps = 0


class Goblin(Entity):
    names = iter(["Snik", "Grub", "Zog"])

    def __init__(self, x, y):
        super().__init__(x, y, hp=12, attack=4)
        self.name = next(Goblin.names)


class Game:
    def __init__(self, seed):
        self.rand = make_rng(seed)
        self.bus = EventBus()
        self.log = []
        self.state = "explore"
        self.monsters = {}
        self.items = {}
        self.enemy = None
        self.turn = 0
        self.grid = [list(row) for row in MAP.strip().split("\n")]
        self.height = len(self.grid)
        self.width = max(map(len, self.grid))
        self.load()
        self.register_events()

    def load(self):
        for y, row in enumerate(self.grid):
            for x, ch in enumerate(row):
                if ch == "@":
                    self.hero = Hero(x, y)
                elif ch == "g":
                    self.monsters[(x, y)] = Goblin(x, y)
                elif ch in "KTD":
                    self.items[x, y] = {"K": "key", "T": "treasure", "D": "door"}[ch]
                elif ch == "E":
                    self.exit = (x, y)
                if ch in "@gKTD":
                    self.grid[y][x] = "."

    def register_events(self):
        bus = self.bus

        @bus.on("pickup")
        def on_pickup(item):
            self.hero.inventory.append(item)
            self.say(f"You pick up the {item}.")

        @bus.on("pickup")
        def on_treasure(item):
            if item == "treasure":
                self.hero.gold += 50 + self.rand(50)
                self.say("Gold: %d" % self.hero.gold)

        @bus.on("encounter")
        def on_encounter(monster):
            self.state = "fight"
            self.enemy = monster
            self.say("A goblin called {name} appears! ({hp} hp)".format(name=monster.name, hp=monster.hp))

        @bus.on("death")
        def on_death(who):
            if who is self.hero:
                self.state = "lost"
                self.say("You die.")
            else:
                del self.monsters[who.pos]
                self.enemy = None
                self.state = "explore"
                self.say(f"{who.name} is defeated.")

    def say(self, message):
        self.log.append(f"{self.turn:>3}: {message}")

    def passable(self, x, y):
        if not (0 <= y < self.height and 0 <= x < len(self.grid[y])):
            return False
        return self.grid[y][x] != "#"

    def neighbours(self, pos):
        x, y = pos
        for name, (dx, dy) in DIRS.items():
            if self.passable(x + dx, y + dy):
                yield name, (x + dx, y + dy)

    def path_to(self, goal):
        start = self.hero.pos
        came = {start: None}
        todo = deque([start])
        while todo:
            current = todo.popleft()
            if current == goal:
                break
            for name, nxt in self.neighbours(current):
                if nxt in came:
                    continue
                if self.items.get(nxt) == "door" and "key" not in self.hero.inventory:
                    continue
                came[nxt] = (current, name)
                todo.append(nxt)
        if goal not in came:
            return None
        path = []
        node = goal
        while came[node] is not None:
            node, step = came[node]
            path.append(step)
        return path[::-1]

    def move(self, direction):
        dx, dy = DIRS[direction]
        nx, ny = self.hero.x + dx, self.hero.y + dy
        if not self.passable(nx, ny):
            self.say(f"Bump ({direction}).")
            return False
        if (nx, ny) in self.monsters:
            self.bus.emit("encounter", monster=self.monsters[(nx, ny)])
            return False
        item = self.items.get((nx, ny))
        if item == "door":
            if "key" not in self.hero.inventory:
                self.say("The door is locked.")
                return False
            self.hero.inventory.remove("key")
            self.say("You unlock the door.")
            self.items.pop((nx, ny))
        elif item:
            del self.items[(nx, ny)]
            self.bus.emit("pickup", item=item)
        self.hero.x, self.hero.y = nx, ny
        self.hero.steps += 1
        return True

    def fight_round(self):
        hero, enemy = self.hero, self.enemy
        roll = lambda power: max(1, power - 2 + self.rand(5))
        damage = roll(hero.attack)
        enemy.hp -= damage
        self.say(f"You hit {enemy.name} for {damage} -> {max(enemy.hp, 0)}")
        if not enemy.alive:
            self.bus.emit("death", who=enemy)
            return
        damage = roll(enemy.attack)
        hero.hp -= damage
        self.say(f"{enemy.name} hits you for {damage} -> {hero.hp}")
        if not hero.alive:
            self.bus.emit("death", who=hero)

    def render(self):
        rows = []
        for y in range(self.height):
            chars = []
            for x in range(len(self.grid[y])):
                if (x, y) == self.hero.pos:
                    chars.append("@")
                elif (x, y) in self.monsters:
                    chars.append("g")
                elif (x, y) in self.items:
                    chars.append(self.items[(x, y)][0].upper())
                else:
                    chars.append(self.grid[y][x])
            rows.append("".join(chars))
        return "\n".join(rows)

    def choose_goal(self):
        inv = self.hero.inventory
        wanted = [
            lambda: self.find_item("treasure"),
            lambda: self.find_item("key") if "key" not in inv else None,
            lambda: self.find_item("door") if "key" in inv else None,
            lambda: self.exit,
        ]
        for probe in wanted:
            goal = probe()
            if goal and self.path_to(goal):
                return goal
        return None

    def find_item(self, kind):
        return next((p for p, name in self.items.items() if name == kind), None)

    def run(self, limit=200):
        actions = {
            "explore": self.explore,
            "fight": self.fight_round,
        }
        while self.state in actions and self.turn < limit:
            self.turn += 1
            actions[self.state]()
            self.bus.dispatch()
        return self.state

    def explore(self):
        if self.hero.pos == self.exit:
            self.state = "won"
            self.say("You escape!")
            return
        goal = self.choose_goal()
        if goal is None:
            self.say("Nowhere to go.")
            self.state = "lost"
            return
        path = self.path_to(goal)
        self.move(path[0])
        if self.hero.pos == self.exit:
            self.state = "won"
            self.say("You escape!")


def main():
    results = []
    for seed in (7, 99, 2026):
        Goblin.names = iter(["Snik", "Grub", "Zog"])
        game = Game(seed)
        print("=== seed", seed, "===")
        print(game.render())
        outcome = game.run()
        for line in game.log:
            print(line)
        print(game.render())
        hero = game.hero
        print(f"outcome={outcome!r} hp={hero.hp} gold={hero.gold} steps={hero.steps}")
        print("inventory:", sorted(hero.inventory), "monsters left:", len(game.monsters))
        results.append((seed, outcome, hero.hp, game.turn))
    results.sort(key=lambda r: (r[1] != "won", -r[2]))
    for rank, (seed, outcome, hp, turns) in enumerate(results, 1):
        print(rank, seed, outcome.upper().center(8, "-"), str(hp).rjust(3, "0"), turns)

    counters = []
    for i in range(3):
        counters.append(lambda step, i=i: i * step)
    print([c(10) for c in counters])
    late = [lambda: i for i in range(3)]
    print([f() for f in late])
    commands = {"double": lambda v: v * 2, "neg": lambda v: -v, "sq": lambda v: v ** 2}
    value = 3
    for name in ["double", "sq", "neg", "double"]:
        value = commands[name](value)
    print(value, *commands, sep=", ")


if __name__ == "__main__":
    main()
