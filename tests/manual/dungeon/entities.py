"""Creatures: the hero and the monsters."""
from items import Effect, Inventory, Item, Potion, ItemError


class Entity:
    glyph = "?"
    next_id = 0

    def __init__(self, name, pos, hp, attack, defense):
        Entity_counter.value += 1
        self.id = Entity_counter.value
        self.name = name
        self.pos = pos
        self.hp = hp
        self.max_hp = hp
        self.base_attack = attack
        self.base_defense = defense
        self.effects = []

    @classmethod
    def describe_class(cls):
        return f"{cls.__name__} '{cls.glyph}'"

    def bonus(self, stat):
        return sum(e.amount for e in self.effects if e.stat == stat)

    def attack_value(self):
        return self.base_attack + self.bonus("attack")

    def defense_value(self):
        return self.base_defense + self.bonus("defense")

    def alive(self):
        return self.hp > 0

    def heal(self, amount):
        before = self.hp
        self.hp = min(self.max_hp, self.hp + amount)
        return self.hp - before

    def take_damage(self, amount):
        amount = max(0, amount)
        self.hp -= amount
        return amount

    def add_effect(self, effect):
        self.effects = [e for e in self.effects if e.name != effect.name] + [effect]

    def tick_effects(self):
        expired = []
        for effect in self.effects[:]:
            if effect.stat == "hp":
                self.hp += effect.amount
            if not effect.tick():
                self.effects.remove(effect)
                expired.append(effect.name)
        return expired

    def on_death(self, game):
        game.log("death", who=self.name, turn=game.turn)

    def __str__(self):
        return f"{self.name}#{self.id} hp={self.hp}/{self.max_hp}"


class Counter:
    def __init__(self):
        self.value = 0


Entity_counter = Counter()


class Monster(Entity):
    glyph = "m"
    xp = 5
    sight = 7

    def __init__(self, pos, name="monster", hp=10, attack=3, defense=0):
        super().__init__(name, pos, hp, attack, defense)
        self.awake = False

    def choose_step(self, game):
        hero = game.hero
        distance = abs(hero.pos[0] - self.pos[0]) + abs(hero.pos[1] - self.pos[1])
        if not self.awake:
            self.awake = distance <= self.sight
            return None
        others = {m.pos for m in game.monsters if m is not self and m.alive()}
        path = game.finder.find(self.pos, hero.pos, others)
        return path[0] if path else None

    def on_death(self, game):
        super().on_death(game)
        game.hero.gain_xp(self.xp, game)


class Rat(Monster):
    glyph = "r"
    xp = 3

    def __init__(self, pos):
        super().__init__(pos, "rat", hp=6, attack=3)


class Goblin(Monster):
    glyph = "g"
    xp = 7

    def __init__(self, pos):
        super().__init__(pos, "goblin", hp=12, attack=5, defense=1)
        self.gold = 4


class Troll(Monster):
    glyph = "T"
    xp = 20
    sight = 5

    def __init__(self, pos):
        super().__init__(pos, "troll", hp=26, attack=7, defense=2)

    def tick_effects(self):
        if self.alive():
            self.heal(1)
        return super().tick_effects()


class Snake(Monster):
    glyph = "s"
    xp = 8

    def __init__(self, pos):
        super().__init__(pos, "snake", hp=9, attack=4)

    def poison(self):
        return Effect("poison", "hp", -1, turns=3)


class Hero(Entity):
    glyph = "@"

    def __init__(self, name, pos):
        super().__init__(name, pos, hp=60, attack=6, defense=2)
        self.inventory = Inventory(limit=6)
        self.weapon = None
        self.armor = None
        self.level = 1
        self.xp = 0
        self.gold = 0
        self.kills = []

    def attack_value(self):
        extra = self.weapon.damage if self.weapon else 0
        return super().attack_value() + extra

    def defense_value(self):
        extra = self.armor.defense if self.armor else 0
        return super().defense_value() + extra

    def gain_xp(self, amount, game):
        self.xp += amount
        while self.xp >= self.threshold():
            self.xp -= self.threshold()
            self.level += 1
            self.max_hp += 8
            self.hp = self.max_hp
            self.base_attack += 1
            self.base_defense += self.level % 2
            game.log("level", level=self.level, hp=self.max_hp)

    def threshold(self):
        return 10 * self.level ** 2

    def equip(self):
        weapon = self.inventory.best("weapon", "damage")
        armor = self.inventory.best("armor", "defense")
        changed = []
        if weapon is not None and weapon is not self.weapon:
            self.weapon = weapon
            changed.append(weapon.name)
        if armor is not None and armor is not self.armor:
            self.armor = armor
            changed.append(armor.name)
        return changed

    def quaff(self, game):
        potions = self.inventory.of_kind("potion")
        if not potions:
            return False
        wanted = "heal" if self.hp * 2 < self.max_hp else "strength"
        for potion in sorted(potions, key=lambda p: p.power, reverse=True):
            if potion.effect == wanted:
                self.inventory.remove(potion)
                if wanted == "heal":
                    gained = self.heal(potion.power)
                    game.log("drink", item=potion.name, gained=gained)
                else:
                    self.add_effect(Effect("strength", "attack", potion.power, potion.turns))
                    game.log("drink", item=potion.name, gained=potion.power)
                return True
        return False


MONSTER_TABLE = [(Rat, 5), (Goblin, 4), (Snake, 2), (Troll, 1)]
