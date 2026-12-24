"""The arena: a tournament between fighters with skills, run round by round."""
import json
import math

from rng import Rng

SKILLS = {}
ELEMENTS = ("fire", "ice", "storm")
TABLE = {
    ("fire", "ice"): 2.0,
    ("ice", "storm"): 2.0,
    ("storm", "fire"): 2.0,
}


def skill(name, cost=1):
    def register(func):
        SKILLS[name] = {"func": func, "cost": cost, "doc": name.replace("_", " ")}
        return func
    return register


@skill("strike")
def strike(me, foe, rng):
    return foe.hurt(me.power + rng.randint(0, 3))


@skill("fire_ball", cost=3)
def fire_ball(me, foe, rng):
    return foe.hurt(int((me.power + 4) * TABLE.get(("fire", foe.element), 1.0)))


@skill("ice_lance", cost=3)
def ice_lance(me, foe, rng):
    foe.statuses["chill"] = 2
    return foe.hurt(int(me.power * TABLE.get(("ice", foe.element), 1.0)))


@skill("mend", cost=2)
def mend(me, foe, rng):
    before = me.hp
    me.hp = min(me.max_hp, me.hp + 9)
    return me.hp - before


@skill("flurry", cost=4)
def flurry(me, foe, rng):
    hits = [foe.hurt(me.power // 2 + rng.randint(0, 1)) for _ in range(3)]
    return sum(hits)


class Fighter:
    count = 0
    element = "none"
    moves = ["strike"]

    def __init__(self, name, hp, power, *, speed=5):
        self.name = name
        self.hp = self.max_hp = hp
        self.power = power
        self.speed = speed
        self.energy = 0
        self.statuses = {}
        self.wins = self.losses = 0
        self.damage_done = 0

    def hurt(self, amount):
        amount = max(1, amount)
        self.hp -= amount
        return amount

    def reset(self):
        self.hp = self.max_hp
        self.energy = 0
        self.statuses.clear()

    def initiative(self, rng):
        penalty = 3 if "chill" in self.statuses else 0
        return self.speed + rng.randint(1, 6) - penalty

    def pick(self, foe, rng):
        affordable = [m for m in self.moves if SKILLS[m]["cost"] <= self.energy]
        if not affordable:
            return None
        if "mend" in affordable and self.hp * 3 < self.max_hp:
            return "mend"
        best = max(SKILLS[m]["cost"] for m in affordable)
        return rng.choice([m for m in affordable if SKILLS[m]["cost"] == best])

    def act(self, foe, rng):
        self.energy += 2
        move = self.pick(foe, rng)
        if move is None:
            return f"{self.name} waits"
        info = SKILLS[move]
        self.energy -= info["cost"]
        amount = info["func"](self, foe, rng)
        if move != "mend":
            self.damage_done += amount
        return f"{self.name} uses {info['doc']} ({amount})"

    def decay(self):
        for key in list(self.statuses.keys()):
            self.statuses[key] -= 1
            if self.statuses[key] <= 0:
                del self.statuses[key]

    def __repr__(self):
        return f"{type(self).__name__}({self.name!r}, {self.hp}/{self.max_hp})"


class Mage(Fighter):
    element = "fire"
    moves = Fighter.moves + ["fire_ball", "mend"]

    def __init__(self, name, **kwargs):
        super().__init__(name, 34, 6, **kwargs)


class Frost(Fighter):
    element = "ice"
    moves = Fighter.moves + ["ice_lance"]

    def __init__(self, name, **kwargs):
        super().__init__(name, 40, 7, **kwargs)


class Rogue(Fighter):
    element = "storm"
    moves = Fighter.moves + ["flurry"]

    def __init__(self, name, speed=8):
        super().__init__(name, 36, 6, speed=speed)


class Knight(Fighter):
    moves = ["strike", "mend"]

    def __init__(self, name):
        super().__init__(name, 52, 7, speed=3)

    def hurt(self, amount):
        return super().hurt(amount - 2)


class Bracket:
    def __init__(self, fighters):
        self.fighters = list(fighters)
        self.index = 0

    def __iter__(self):
        for i, first in enumerate(self.fighters):
            for second in self.fighters[i + 1:]:
                yield (first, second)

    def __len__(self):
        n = len(self.fighters)
        return n * (n - 1) // 2


class Countdown:
    def __init__(self, start):
        self.left = start

    def __iter__(self):
        return self

    def __next__(self):
        if self.left <= 0:
            raise StopIteration
        self.left -= 1
        return self.left


def duel(a, b, rng, limit=30):
    a.reset()
    b.reset()
    lines = []
    for round_number in range(1, limit + 1):
        order = sorted([a, b], key=lambda f: (f.initiative(rng), f.name), reverse=True)
        for actor, target in (order, order[::-1]):
            if actor.hp <= 0:
                break
            lines.append(f"r{round_number}: {actor.act(target, rng)}")
            if target.hp <= 0:
                return actor, target, round_number, lines
        a.decay()
        b.decay()
    winner, loser = (a, b) if a.hp / a.max_hp >= b.hp / b.max_hp else (b, a)
    return winner, loser, limit, lines


def elo(ratings, winner, loser, k=32):
    expected = 1 / (1 + 10 ** ((ratings[loser] - ratings[winner]) / 400))
    delta = k * (1 - expected)
    ratings[winner] += delta
    ratings[loser] -= delta
    return delta


def tournament(seed=11, seasons=3):
    print(" arena ".center(60, "+"))
    rng = Rng(seed)
    fighters = [Mage("Ilse"), Frost("Boreas", speed=4), Rogue("Vex"), Knight("Roland"), Mage("Pyr", speed=7)]
    ratings = {f.name: 1000.0 for f in fighters}
    matrix = [[0] * len(fighters) for _ in fighters]
    names = [f.name for f in fighters]
    bracket = Bracket(fighters)
    print(f"{len(fighters)} fighters, {len(bracket)} duels per season")
    print(fighters)
    for season in range(seasons):
        for a, b in bracket:
            winner, loser, rounds, lines = duel(a, b, rng)
            winner.wins += 1
            loser.losses += 1
            matrix[names.index(winner.name)][names.index(loser.name)] += 1
            delta = elo(ratings, winner.name, loser.name)
            if season == 0:
                print(f"{a.name:>7} vs {b.name:<7} -> {winner.name:<7} in {rounds:2d} (+{delta:.2f}) {lines[-1]}")
    print()
    standings = sorted(fighters, key=lambda f: (f.wins, ratings[f.name]), reverse=True)
    header = " | ".join(["name".ljust(8), "W", "L", "rating", "damage"])
    print(header)
    print("-" * len(header))
    for place, fighter in enumerate(standings, 1):
        print(f"{fighter.name:<8} | {fighter.wins} | {fighter.losses} | {ratings[fighter.name]:6.1f} | {fighter.damage_done:6}")
    for name, row in zip(names, matrix):
        print(f"{name[:3]} {row} = {sum(row)}")
    print("beaten by nobody:", [n for i, n in enumerate(names) if not any(row[i] for row in matrix)])
    print("total wins:", sum(map(sum, matrix)), "columns:", [sum(c) for c in zip(*matrix)])
    champion = standings[0]
    print(f"champion {champion.name} the {type(champion).__name__.lower()} of {champion.element}")
    print(f"mean rating {math.fsum(ratings.values()) / len(ratings):.6f}")
    print(json.dumps({name: round(value, 3) for name, value in ratings.items()}, sort_keys=True))
    by_element = {element: [f.name for f in fighters if f.element == element] for element in ELEMENTS + ("none",)}
    print(by_element)
    print(sorted(SKILLS), [SKILLS[k]["cost"] for k in sorted(SKILLS)])
    print(Mage.moves, Fighter.moves, Knight.moves)
    for number in Countdown(4):
        print(number, end=" ")
    print("go!")
    print(list(Countdown(5)), sum(Countdown(10)), max(Countdown(3)))
    x = 0
    while (x := x + 3) < 20:
        x += 1
    print(x, *names, sep=" / ")
    flags = 0b1010
    flags |= 1 << 4
    flags ^= 0b0010
    flags &= ~0b1000
    flags >>= 1
    flags <<= 2
    big = 7
    big **= 3
    big //= 4
    big %= 13
    print(flags, bin(flags), hex(flags * 255), big, ~big, -big // 3, -big % 3)
    print("%-8s|%+d|%05.1f|%x|%o|%.2e|100%%|%r" % ("hi", 5, 3.14159, 255, 8, 12345.678, "q'"))
    print("%(who)s has %(hp)03d" % {"who": champion.name, "hp": champion.max_hp})
    template = "{name:>{width}}|{value:{width}.{precision}f}|"
    print(template.format(name="pi", value=math.pi, width=10, precision=3))
    print("{0[0]} {1[name]} {2.name}".format(names, {"name": "bo"}, champion))
    banner = """
    ARENA
      "closed" until {season}
    """.format(season=seasons + 1)
    print(banner)
    message = ("the " "arena "
               "sleeps")
    total = 1 + 2 + \
        3
    print(message, total, f"{message!r:>24}|", f"{total > 3}", f"{None}", f"{True:>6}|", f"{f'{total:03}'}!")
    merged = {"a": 1, "b": 2}
    merged.update({"b": 3})  # zen: no dict | dict
    keys = sorted(merged.keys())
    print(merged, keys, list(merged.values()), max(merged, key=merged.get))
    lookup = dict(zip(names, range(len(names))))
    print(lookup, list(lookup)[::2], dict([(v, k) for k, v in lookup.items()])[2])
    print(isinstance(champion, (Mage, Rogue)), isinstance(champion, Fighter), issubclass(Knight, Fighter))
    print(hasattr(champion, "hp"), hasattr(champion, "mana"), getattr(champion, "mana", -1), callable(duel), callable(3))
    setattr(champion, "title", "Grand " + champion.name)
    print(champion.title, champion.title.split(" ", 1))
    print(list(range(10, 0, -3)), 7 in range(0, 20, 7), len(range(3, 30, 4)), list(reversed(range(5))))
    assert total == 6, "math broke"
    try:
        assert champion.hp > 10 ** 6, f"{champion.name} is mortal"
    except AssertionError as error:
        print("assert:", error)


def recursion_report():
    print(" recursion ".center(60, "+"))

    def permutations(items):
        if len(items) <= 1:
            yield items
            return
        for i, head in enumerate(items):
            for tail in permutations(items[:i] + items[i + 1:]):
                yield [head] + tail

    def subsets(items):
        result = [[]]
        for item in items:
            result += [subset + [item] for subset in result]
        return result

    def hanoi(n, source, target, spare, moves):
        if n == 0:
            return moves
        hanoi(n - 1, source, spare, target, moves)
        moves.append(source + target)
        hanoi(n - 1, spare, target, source, moves)
        return moves

    def evaluate(node):
        if not isinstance(node, list):
            return node
        op, *args = node
        values = [evaluate(a) for a in args]
        if op == "+":
            return sum(values)
        if op == "*":
            return math.prod(values)
        if op == "-":
            return values[0] - sum(values[1:])
        raise ValueError("unknown operator: " + op)

    def parse(text):
        tokens = text.replace("(", " ( ").replace(")", " ) ").split()
        position = 0

        def read():
            nonlocal position
            token = tokens[position]
            position += 1
            if token == "(":
                node = []
                while tokens[position] != ")":
                    node.append(read())
                position += 1
                return node
            try:
                return int(token)
            except ValueError:
                try:
                    return float(token)
                except ValueError:
                    return token

        return read()

    for perm in permutations(["a", "b", "c"]):
        print("".join(perm), end=";")
    print()
    print(subsets([1, 2, 3, 4])[-5:], len(subsets(list(range(8)))))
    print(hanoi(4, "A", "C", "B", [])[:7])
    for text in ["(+ 1 2 (* 3 4))", "(- 10 (+ 1 2) 3.5)", "(* 2 2 2 2)", "(/ 1 2)", "(+ 1 2", "(+ 1 x)"]:
        try:
            tree = parse(text)
            print(text, "=>", tree, "=", evaluate(tree))
        except ValueError as error:
            print(text, "error:", error)
        except IndexError:
            print(text, "error: unbalanced")
        except TypeError:
            print(text, "error: bad type")
