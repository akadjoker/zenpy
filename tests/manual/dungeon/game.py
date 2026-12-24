"""The turn loop, combat, the event log and save/load."""
import json

from dmap import STAIRS, generate
from entities import Hero, MONSTER_TABLE, Monster, Rat, Goblin, Snake, Troll, Entity_counter
from items import Armor, BagFullError, Effect, ItemError, Potion, Weapon, item_from_dict, Item
from pathfinding import PathFinder, manhattan
from rng import Rng

LOOT = [
    (lambda: Potion("healing potion", "heal", 18), 6),
    (lambda: Potion("strength potion", "strength", 3, turns=8, value=9), 2),
    (lambda: Weapon("dagger", 2, weight=1.0, value=6), 3),
    (lambda: Weapon("long sword", 5, value=25), 1),
    (lambda: Armor("leather vest", 1, value=8), 3),
    (lambda: Armor("chain mail", 3, weight=9.0, value=30), 1),
    (lambda: Item("gem", weight=0.1, value=40), 2),
]

TEMPLATES = {
    "hit": "{who} hits {target} for {amount}",
    "miss": "{who} misses {target}",
    "death": "{who} dies on turn {turn}",
    "level": "level {level}! max hp {hp}",
    "drink": "drinks {item} (+{gained})",
    "pickup": "picks up {item}",
    "full": "{reason}",
    "leave": "leaves {item!r} behind",
    "equip": "equips {items}",
    "poison": "{who} is poisoned",
    "expire": "{who}: {effect} wears off",
    "stairs": "descends to floor {floor}",
}

CLASSES = {"rat": Rat, "goblin": Goblin, "snake": Snake, "troll": Troll}


def first_match(candidates, default=None):
    # zen: next((... for ...), default) is not supported (documented)
    for candidate in candidates:
        return candidate
    return default


class Game:
    def __init__(self, seed, hero_name="Ada"):
        self.rng = Rng(seed)
        self.seed = seed
        self.turn = 0
        self.floor = 0
        self.events = []
        self.counts = {}
        self.hero = Hero(hero_name, (0, 0))
        self.new_floor()

    def log(self, kind, **details):
        text = TEMPLATES[kind].format(**details)
        self.events.append((self.turn, kind, text))
        self.counts[kind] = self.counts.get(kind, 0) + 1

    def new_floor(self):
        self.floor += 1
        self.dungeon, self.attempts = generate(self.rng)
        self.finder = PathFinder(self.dungeon)
        rooms = self.dungeon.rooms
        self.hero.pos = rooms[0].center()
        self.stairs = rooms[-1].center()
        taken = {self.hero.pos, self.stairs}
        self.monsters = []
        self.loot = {}
        for room in rooms[1:]:
            free = [c for c in room.cells() if c not in taken]
            self.rng.shuffle(free)
            for _ in range(self.rng.randint(0, 1 + self.floor // 2)):
                cls = self.rng.weighted(MONSTER_TABLE)
                pos = free.pop()
                taken.add(pos)
                self.monsters.append(cls(pos))
            if self.rng.chance(75):
                pos = free.pop()
                taken.add(pos)
                self.loot[pos] = self.rng.weighted(LOOT)()

    def monster_at(self, pos):
        return first_match([m for m in self.monsters if m.pos == pos and m.alive()])

    def fight(self, attacker, defender):
        if self.rng.chance(15):
            self.log("miss", who=attacker.name, target=defender.name)
            return 0
        swing = attacker.attack_value() + self.rng.randint(-2, 2)
        dealt = defender.take_damage(swing - defender.defense_value())
        self.log("hit", who=attacker.name, target=defender.name, amount=dealt)
        if isinstance(attacker, Snake) and dealt > 0 and self.rng.chance(40):
            defender.add_effect(attacker.poison())
            self.log("poison", who=defender.name)
        if not defender.alive():
            defender.on_death(self)
            if isinstance(defender, Monster):
                self.hero.kills.append(defender.name)
                self.hero.gold += getattr(defender, "gold", 0)
        return dealt

    def pick_up(self):
        item = self.loot.get(self.hero.pos)
        if item is None:
            return
        try:
            self.hero.inventory.add(item)
        except BagFullError as error:
            self.log("full", reason=str(error))
            cheapest = self.hero.inventory.cheapest()
            if cheapest < item:
                self.hero.inventory.remove(cheapest)
                self.hero.gold += cheapest.value // 2
                self.hero.inventory.add(item)
                del self.loot[self.hero.pos]
            else:
                self.log("leave", item=item.name)
                del self.loot[self.hero.pos]
        else:
            self.log("pickup", item=item.name)
            del self.loot[self.hero.pos]
        finally:
            changed = self.hero.equip()
            if changed:
                self.log("equip", items=" and ".join(changed))

    def target(self):
        hero = self.hero.pos
        visible = [m for m in self.monsters if m.alive() and manhattan(hero, m.pos) <= 6]
        if visible:
            return min(visible, key=lambda m: (manhattan(hero, m.pos), m.hp, m.id)).pos
        if self.loot:
            nearest = sorted(self.loot, key=lambda p: (manhattan(hero, p), p))
            if manhattan(hero, nearest[0]) <= 14:
                return nearest[0]
        return self.stairs

    def hero_turn(self):
        hero = self.hero
        if hero.hp * 2 < hero.max_hp or any(manhattan(hero.pos, m.pos) == 1 for m in self.monsters if m.alive()):
            if hero.quaff(self):
                return
        path = self.finder.find(hero.pos, self.target())
        if not path:
            path = self.finder.find(hero.pos, self.stairs)
        if not path:
            return
        step = path[0]
        enemy = self.monster_at(step)
        if enemy:
            self.fight(hero, enemy)
        else:
            hero.pos = step
            self.pick_up()

    def monsters_turn(self):
        for monster in self.monsters:
            if not monster.alive() or not self.hero.alive():
                continue
            step = monster.choose_step(self)
            if step is None:
                continue
            if step == self.hero.pos:
                self.fight(monster, self.hero)
            elif self.monster_at(step) is None:
                monster.pos = step

    def play_turn(self):
        self.turn += 1
        self.hero_turn()
        self.monsters_turn()
        for creature in [self.hero] + self.monsters:
            if creature.alive():
                for name in creature.tick_effects():
                    self.log("expire", who=creature.name, effect=name)
        if self.turn % 12 == 0 and self.hero.alive():
            self.hero.heal(1)
        self.monsters = [m for m in self.monsters if m.alive()]
        if self.hero.alive() and self.hero.pos == self.stairs:
            self.log("stairs", floor=self.floor + 1)
            self.new_floor()

    def run(self, max_turns, max_floor):
        while self.hero.alive() and self.turn < max_turns and self.floor <= max_floor:
            self.play_turn()
            yield self.turn

    def markers(self):
        marks = {pos: "!" for pos in self.loot}
        marks.update({m.pos: m.glyph for m in self.monsters})
        marks[self.hero.pos] = self.hero.glyph
        return marks

    def snapshot(self):
        hero = self.hero
        return {
            "seed": self.seed,
            "turn": self.turn,
            "floor": self.floor,
            "rng": self.rng.state,
            "hero": {
                "name": hero.name,
                "pos": list(hero.pos),
                "hp": hero.hp,
                "max_hp": hero.max_hp,
                "level": hero.level,
                "xp": hero.xp,
                "gold": hero.gold,
                "items": [item.to_dict() for item in hero.inventory],
                "weapon": hero.weapon.name if hero.weapon else None,
                "armor": hero.armor.name if hero.armor else None,
                "effects": [effect.to_dict() for effect in hero.effects],
                "kills": hero.kills,
            },
            "monsters": [{"kind": m.name, "pos": list(m.pos), "hp": m.hp, "awake": m.awake}
                         for m in self.monsters],
            "loot": {f"{x},{y}": item.to_dict() for (x, y), item in self.loot.items()},
            "tiles": ["".join(row) for row in self.dungeon.tiles],
        }

    def save(self, filename):
        with open(filename, "w") as handle:
            json.dump(self.snapshot(), handle, indent=2, sort_keys=True)

    @classmethod
    def load(cls, filename):
        with open(filename) as handle:
            data = json.load(handle)
        game = cls(data["seed"], data["hero"]["name"])
        game.turn = data["turn"]
        game.floor = data["floor"]
        game.rng.state = data["rng"]
        saved = data["hero"]
        hero = game.hero
        hero.pos = tuple(saved["pos"])
        for field in ("hp", "max_hp", "level", "xp", "gold", "kills"):
            setattr(hero, field, saved[field])
        hero.inventory.items = [item_from_dict(entry) for entry in saved["items"]]
        hero.weapon = first_match([i for i in hero.inventory if i.name == saved["weapon"]])
        hero.armor = first_match([i for i in hero.inventory if i.name == saved["armor"]])
        hero.effects = [Effect(**entry) for entry in saved["effects"]]
        game.monsters = []
        for entry in data["monsters"]:
            monster = CLASSES[entry["kind"]](tuple(entry["pos"]))
            monster.hp, monster.awake = entry["hp"], entry["awake"]
            game.monsters.append(monster)
        game.loot = {}
        for key, entry in data["loot"].items():
            x, y = [int(part) for part in key.split(",")]  # zen: map(int, ...) fails
            game.loot[x, y] = item_from_dict(entry)
        game.dungeon.tiles = [list(row) for row in data["tiles"]]
        game.stairs = first_match([(x, y) for y, row in enumerate(game.dungeon.tiles)
                                   for x, tile in enumerate(row) if tile == STAIRS])
        game.finder = PathFinder(game.dungeon)
        return game
