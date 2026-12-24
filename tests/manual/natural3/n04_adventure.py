"""A small text adventure driven by a script of commands."""
from enum import Enum, auto, Flag
from textwrap import dedent, fill


class Direction(Enum):
    NORTH = "n"
    SOUTH = "s"
    EAST = "e"
    WEST = "w"

    @property
    def opposite(self):
        return {
            Direction.NORTH: Direction.SOUTH,
            Direction.SOUTH: Direction.NORTH,
            Direction.EAST: Direction.WEST,
            Direction.WEST: Direction.EAST,
        }[self]

    @classmethod
    def parse(cls, word):
        for d in cls:
            if word in (d.value, d.name.lower()):
                return d
        raise ValueError(f"{word!r} is not a direction")


class State(Enum):
    PLAYING = auto()
    WON = auto()
    DEAD = auto()


class Trait(Flag):
    NONE = 0
    TAKE = auto()
    LIGHT = auto()
    KEY = auto()


class Item:
    def __init__(self, name, text, traits=Trait.TAKE):
        self.name = name
        self.text = text
        self.traits = traits

    def __repr__(self):
        return f"<Item {self.name}>"


class Room:
    def __init__(self, name, text, *, dark=False):
        self.name = name
        self.text = dedent(text).strip()
        self.dark = dark
        self.exits = {}
        self.items = {}
        self.locked = set()

    def connect(self, direction, other, locked=False):
        self.exits[direction] = other
        other.exits[direction.opposite] = self
        if locked:
            self.locked.add(direction)

    def put(self, *items):
        self.items.update({item.name: item for item in items})
        return self


class Game:
    def __init__(self):
        hall = Room("Hall", """
            A cold stone hall. Dust covers everything, and something
            has been dragged across the floor towards the east.
        """)
        cellar = Room("Cellar", "Barrels, and the smell of old wine.", dark=True)
        garden = Room("Garden", "Snow on the hedges. The gate is behind you.")
        hall.put(Item("lamp", "An oil lamp, still full.", Trait.TAKE | Trait.LIGHT), Item("statue", "Too heavy.", Trait.NONE))
        cellar.put(Item("key", "A brass key.", Trait.TAKE | Trait.KEY))
        hall.connect(Direction.EAST, cellar)
        hall.connect(Direction.NORTH, garden, locked=True)
        self.goal = garden
        self.room = hall
        self.bag = {}
        self.state = State.PLAYING
        self.turns = 0
        self.fear = 0

    def has(self, trait):
        return any(item.traits & trait for item in self.bag.values())

    def describe(self):
        if self.room.dark and not self.has(Trait.LIGHT):
            return "It is pitch dark. You hear breathing."
        lines = [f"== {self.room.name} ==", fill(self.room.text, width=50)]
        if self.room.items:
            lines.append("You see: " + ", ".join(sorted(self.room.items)))
        lines.append("Exits: " + ", ".join(d.name.lower() for d in Direction if d in self.room.exits))
        return "\n".join(lines)

    def do(self, line):
        self.turns += 1
        match line.lower().split():
            case []:
                return "Say something."
            case ["look"] | ["l"]:
                return self.describe()
            case ["go", word] | [("n" | "s" | "e" | "w") as word]:
                return self.go(word)
            case ["take", "all"]:
                names = [n for n, i in self.room.items.items() if Trait.TAKE in i.traits]
                return "\n".join(map(self.take, names)) or "Nothing to take."
            case ["take", name]:
                return self.take(name)
            case ["take" | "get", *words] if len(words) > 1:
                return f"One thing at a time, not {len(words)}."
            case ["drop", name] if name in self.bag:
                self.room.put(self.bag.pop(name))
                return f"Dropped: {name}."
            case ["examine", name]:
                item = self.bag.get(name) or self.room.items.get(name)
                return item.text if item else f"There is no {name} here."
            case ["inventory" | "i"]:
                return f"You carry: {', '.join(self.bag) if self.bag else 'nothing'}."
            case ["wait", number] if number.isdigit():
                self.fear += int(number)
                return "Time passes."
            case [verb, *_]:
                return f"I do not know how to {verb}."

    def take(self, name):
        item = self.room.items.get(name)
        if item is None:
            return f"There is no {name} here."
        if not item.traits & Trait.TAKE:
            return f"You cannot take the {name}. {item.text}"
        self.bag[name] = self.room.items.pop(name)
        return f"Taken: {name}."

    def go(self, word):
        try:
            direction = Direction.parse(word)
        except ValueError as err:
            return f"Where? {err}."
        if direction not in self.room.exits:
            return "You cannot go that way."
        if direction in self.room.locked:
            if not self.has(Trait.KEY):
                return "The gate is locked."
            self.room.locked.discard(direction)
        self.room = self.room.exits[direction]
        if self.room.dark and not self.has(Trait.LIGHT):
            self.fear += 1
            if self.fear > 2:
                self.state = State.DEAD
                return "Something finds you first."
        if self.room is self.goal:
            self.state = State.WON
        return self.describe()


def play(script):
    game = Game()
    print(game.describe())
    for line in script.strip().splitlines():
        print(f"> {line.strip()}")
        print(game.do(line))
        if game.state is not State.PLAYING:
            break
    match game.state:
        case State.WON:
            print(f"You are free, in {game.turns} turns.")
        case State.DEAD:
            print("The end.")
        case other:
            print("Still here:", other, other.value, repr(other))
    return game


if __name__ == "__main__":
    g = play("""
        look
        n
        go up
        examine lamp
        take statue
        take all
        take lamp key
        e
        get
        take key
        i
        drop spoon
        w
        dance slowly
        go north
    """)
    print(g.bag, g.bag["lamp"].traits, Trait.LIGHT in g.bag["lamp"].traits)
    play("e\nw\ne\nwait 3\nw\ne")
    play("i")
    print(list(Direction), Direction("n"), Direction["WEST"].opposite, len(State), State.WON.name)
