"""Items, inventory and temporary effects."""


class ItemError(Exception):
    """Base class for inventory problems."""


class BagFullError(ItemError):
    def __init__(self, item, limit):
        super().__init__(f"no room for {item.name} (limit {limit})")
        self.item = item
        self.limit = limit


class Item:
    kind = "misc"

    def __init__(self, name, weight=1.0, value=0):
        self.name = name
        self.weight = weight
        self.value = value

    def __eq__(self, other):
        return isinstance(other, Item) and (self.kind, self.name) == (other.kind, other.name)

    def __hash__(self):
        return hash((self.kind, self.name))

    def __lt__(self, other):
        return (self.value, self.name) < (other.value, other.name)

    def __str__(self):
        return f"{self.name} ({self.value}g)"

    def to_dict(self):
        return {"kind": self.kind, "name": self.name, "weight": self.weight, "value": self.value}


class Weapon(Item):
    kind = "weapon"

    def __init__(self, name, damage, weight=3.0, value=10):
        super().__init__(name, weight, value)
        self.damage = damage

    def to_dict(self):
        data = super().to_dict()
        data["damage"] = self.damage
        return data

    def __str__(self):
        return f"{self.name} +{self.damage} ({self.value}g)"


class Armor(Item):
    kind = "armor"

    def __init__(self, name, defense, weight=5.0, value=12):
        super().__init__(name, weight, value)
        self.defense = defense

    def to_dict(self):
        data = super().to_dict()
        data.update({"defense": self.defense})
        return data


class Potion(Item):
    kind = "potion"

    def __init__(self, name, effect, power, turns=0, weight=0.5, value=5):
        super().__init__(name, weight, value)
        self.effect = effect
        self.power = power
        self.turns = turns

    def to_dict(self):
        data = super().to_dict()
        data.update(effect=self.effect, power=self.power, turns=self.turns)
        return data


ITEM_CLASSES = {cls.kind: cls for cls in [Item, Weapon, Armor, Potion]}


def item_from_dict(data):
    data = dict(data)
    kind = data.pop("kind")
    cls = ITEM_CLASSES[kind]
    return cls(**data)


class Inventory:
    def __init__(self, limit=6):
        self.limit = limit
        self.items = []

    def add(self, item):
        if len(self.items) >= self.limit:
            raise BagFullError(item, self.limit)
        self.items.append(item)
        return self

    def remove(self, item):
        self.items.remove(item)

    def __len__(self):
        return len(self.items)

    def __iter__(self):
        return iter(self.items)

    def __contains__(self, item):
        return item in self.items

    def total_weight(self):
        return sum(item.weight for item in self.items)

    def total_value(self):
        return sum(map(lambda item: item.value, self.items))

    def of_kind(self, kind):
        return [item for item in self.items if item.kind == kind]

    def best(self, kind, attr):
        return max(self.of_kind(kind), key=lambda item: getattr(item, attr), default=None)

    def cheapest(self):
        return min(self.items, default=None)

    def summary(self):
        counts = {}
        for item in self.items:
            counts[item.name] = counts.get(item.name, 0) + 1
        return ", ".join(f"{name} x{count}" if count > 1 else name
                         for name, count in sorted(counts.items()))


class Effect:
    def __init__(self, name, stat, amount, turns):
        self.name = name
        self.stat = stat
        self.amount = amount
        self.turns = turns

    def tick(self):
        self.turns -= 1
        return self.turns > 0

    def to_dict(self):
        return {"name": self.name, "stat": self.stat, "amount": self.amount, "turns": self.turns}  # zen: no vars()

    def __repr__(self):
        return f"<{self.name} {self.stat}{self.amount:+d} {self.turns}t>"
