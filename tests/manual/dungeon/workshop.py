"""The workshop: dice, crafting, runes and a flood fill of the last map."""
import heapq
import math

from dmap import FLOOR, WALL
from items import BagFullError, Inventory, Item, ItemError
from rng import Rng

RUNES = "abcdefghijklmnopqrstuvwxyz"

RECIPES = {
    "torch": {"stick": 1, "cloth": 1, "oil": 1},
    "bandage": {"cloth": 2},
    "arrow": {"stick": 1, "flint": 1, "feather": 2},
    "bow": {"stick": 3, "string": 2},
    "fire arrow": {"arrow": 1, "cloth": 1, "oil": 1},
}

PRICES = {"stick": 2, "cloth": 3, "oil": 7, "flint": 1, "feather": 1, "string": 4}


class DiceError(ValueError):
    def __init__(self, text, reason):
        super().__init__(text, reason)
        self.text = text
        self.reason = reason

    def __str__(self):
        return f"bad dice {self.text!r}: {self.reason}"


def parse_dice(text):
    """'3d6+2' -> (3, 6, 2)."""
    body = text.strip().lower().replace(" ", "")
    if "d" not in body:
        raise DiceError(text, "missing d")
    count, _, rest = body.partition("d")
    bonus = 0
    for sign, factor in (("+", 1), ("-", -1)):
        if sign in rest:
            rest, extra = rest.split(sign, 1)
            if not extra.isdigit():
                raise DiceError(text, "bad bonus")
            bonus = factor * int(extra)
            break
    count = int(count) if count else 1
    try:
        sides = int(rest)
    except ValueError as error:
        raise DiceError(text, "bad sides") from error
    if count < 1 or sides < 2:
        raise DiceError(text, "out of range")
    return count, sides, bonus


def distribution(count, sides, bonus=0):
    totals = {bonus: 1}
    for _ in range(count):
        step = {}
        for total, ways in totals.items():
            for face in range(1, sides + 1):
                step[total + face] = step.get(total + face, 0) + ways
        totals = step
    return totals


def dice_report(*specs, **options):
    width = options.get("width", 24)
    for spec in specs:
        try:
            count, sides, bonus = parse_dice(spec)
        except DiceError as error:
            print(error, "|", error.reason)
            continue
        except ValueError as error:
            print("value error:", error)
            continue
        table = distribution(count, sides, bonus)
        space = sum(table.values())
        expected = sum(total * ways for total, ways in table.items()) / space
        mode = max(table, key=table.get)
        print(f"{spec:<8} space={space:<7,d} mean={expected:+.3f} mode={mode} "
              f"range={min(table)}..{max(table)} p(mode)={table[mode] / space:.4%}")
        peak = max(table.values())
        for total in sorted(table)[:6]:
            print(f"   {total:>3}: {'#' * (table[total] * width // peak)}")


class Workbench:
    def __init__(self, **stock):
        self.stock = dict(stock)
        self.log = []
        self.spent = 0

    def have(self, name):
        return self.stock.get(name, 0)

    def take(self, name, amount):
        self.stock[name] -= amount
        if not self.stock[name]:
            del self.stock[name]

    def craft(self, name, depth=0):
        recipe = RECIPES.get(name)
        if recipe is None:
            if name not in PRICES:
                raise KeyError(name)
            self.spent += PRICES[name]
            self.log.append("  " * depth + f"buy {name}")
            self.stock[name] = self.have(name) + 1
            return
        for part, needed in recipe.items():
            while self.have(part) < needed:
                self.craft(part, depth + 1)
        for part, needed in recipe.items():
            self.take(part, needed)
        self.stock[name] = self.have(name) + 1
        self.log.append("  " * depth + f"make {name}")


def raw_cost(name, memo={}):
    if name in memo:
        return memo[name]
    if name in PRICES:
        cost = PRICES[name]
    else:
        cost = sum(raw_cost(part) * amount for part, amount in RECIPES[name].items())
    memo[name] = cost
    return cost


def crafting_report():
    bench = Workbench(stick=2, cloth=1, oil=0)
    for name in ["torch", "fire arrow", "bow", "bandage", "anvil"]:
        try:
            bench.craft(name)
        except KeyError as missing:
            print("cannot craft", missing)
        else:
            print(f"crafted {name}; spent {bench.spent}")
        finally:
            print("  stock:", ", ".join("%s=%d" % pair for pair in sorted(bench.stock.items())))
    print("\n".join(bench.log[-8:]))
    costs = {name: raw_cost(name) for name in RECIPES}
    for name, cost in sorted(costs.items(), key=lambda pair: (-pair[1], pair[0])):
        print("{:.<14}{:>4}".format(name, cost))
    print("{0} costs {1}; {name!r} {cost:03d}".format("bow", costs["bow"], name="arrow", cost=costs["arrow"]))
    heap = []
    for order, (name, cost) in enumerate(costs.items()):
        heapq.heappush(heap, (cost, order, name))
    print("by price:", [heapq.heappop(heap)[2] for _ in range(len(heap))])


def caesar(text, shift):
    out = []
    for ch in text:
        if ch.lower() in RUNES:
            index = (RUNES.index(ch.lower()) + shift) % len(RUNES)
            letter = RUNES[index]
            out.append(letter.upper() if ch.isupper() else letter)
        else:
            out.append(ch)
    return "".join(out)


def rune_report(message):
    secret = caesar(message, 3)
    print(secret)
    print(caesar(secret, -3) == message, caesar(secret, 23) == message)
    words = message.split()
    print(len(words), max(words, key=len), min(words, key=len), sorted(words, key=lambda w: w.lower()))
    print([w[::-1] for w in words])
    print(" ".join(w.capitalize() for w in words))
    print(message.title())
    print(message.swapcase())
    print(message.count("e"), message.find("the"), message.rfind("o"), message.find("zebra"))
    print(message.startswith("The"), message.endswith("."), message.replace("o", "0", 2))
    print(message.rsplit(" ", 2))
    print(" | ".join(message.rpartition(" ")))  # zen: tuples print as lists
    frequency = {}
    for ch in message.lower():
        if ch.isalpha():
            frequency[ch] = frequency.get(ch, 0) + 1
    top = sorted(frequency.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    print(" ".join(f"{letter}{count}" for letter, count in top))
    print("".join(sorted(set(message.lower()) - set(" .,"))))
    print("7".zfill(3), "-7".zfill(4), "ab".center(7, "*"), "x".ljust(4, ".") + "|", "y".rjust(4) + "|")
    print("  padded  ".strip() + "|", "xxhixx".strip("x"), "a\nb\n\nc".splitlines())
    print("abc" * 3, "-" * 0 == "", "b" in "abc", "bd" in "abc", ord("A"), chr(ord("a") + 25))
    print("123".isdigit(), "a1".isalnum(), " ".isspace(), "Ab".islower(), "AB".isupper())


def flood(dungeon, start):
    seen = {start: 0}
    queue = [start]
    while queue:
        here = queue.pop(0)
        for nxt in dungeon.neighbours(here):
            if nxt not in seen:
                seen[nxt] = seen[here] + 1
                queue.append(nxt)
    return seen


def map_report(dungeon, start):
    seen = flood(dungeon, start)
    farthest = max(seen.items(), key=lambda pair: (pair[1], pair[0]))
    cell, distance = farthest
    print(f"reachable {len(seen)} farthest ({cell[0]}, {cell[1]}) at {distance}")
    walls = sum(1 for row in dungeon.tiles for tile in row if tile == WALL)
    total = dungeon.width * dungeon.height
    print(f"walls {walls}/{total} = {walls / total:.3f}; open {total - walls:#06x} {total - walls:o} {total:b}")
    rings = [0] * (distance // 10 + 1)
    for d in seen.values():
        rings[d // 10] += 1
    print("rings:", rings, rings[::-1], rings[::2], rings[-3:])
    overlay = {cell: str(d % 10) for cell, d in seen.items() if d % 5 == 0}
    print("\n".join(dungeon.render(overlay).split("\n")[:12]))
    rows = ["".join(row) for row in dungeon.tiles]
    print(sum(line.count(FLOOR) for line in rows), len([line for line in rows if FLOOR in line]))
    mirrored = [line[::-1] for line in rows]
    print(mirrored != rows, mirrored[::-1] != rows, [line[::-1] for line in mirrored] == rows)


class Sack(Inventory):
    """A bag without a count limit, limited by weight."""

    def __init__(self, capacity):
        super().__init__(limit=1000)
        self.capacity = capacity

    def add(self, item):
        if self.total_weight() + item.weight > self.capacity:
            raise BagFullError(item, self.capacity)
        return super().add(item)

    def __getitem__(self, index):
        return self.items[index]


def sack_report(rng):
    sack = Sack(capacity=12.5)
    catalogue = [("apple", 0.3, 1), ("rope", 2.5, 4), ("anvil", 40.0, 3), ("map", 0.1, 25),
                 ("lamp", 1.7, 9), ("ore", 4.2, 16), ("coin", 0.05, 1)]
    refused = []
    for _ in range(25):
        name, weight, value = rng.choice(catalogue)
        try:
            sack.add(Item(name, weight, value)).add(Item("coin", 0.05, 1))
        except ItemError as error:
            refused.append(str(error))
    print(f"sack {len(sack)} items {sack.total_weight():.2f}/{sack.capacity} value {sack.total_value()}")
    print(sack.summary())
    print(len(refused), refused[:2])
    print(sack[0], sack[-1], sack.cheapest(), max(sack), sack.best("misc", "value"))
    ordered = sorted(sack, reverse=True)
    print([str(item) for item in ordered[:4]])
    print(Item("coin") in sack, Item("crown") in sack, sack.items.count(Item("coin")),
          sack.items.index(Item("coin")))
    print(len({item for item in sack}), len(set(sack.items)))
    unique = {}
    for item in sack:
        unique.setdefault(item, []).append(item.value)
    print([f"{key.name}:{len(values)}" for key, values in unique.items()])
    while sack.items and sack.total_value() > 20:
        sack.remove(max(sack.items))
    print(sack.summary() or "nothing", sack.total_value())


def numbers_report(rng):
    values = [rng.randint(-50, 50) for _ in range(20)]
    print(values)
    print(sum(values), sum(values, 100), min(values), max(values), sorted(values)[:5])
    print([v // 7 for v in values[:8]])
    print([v % 7 for v in values[:8]])
    print([divmod(v, -4)[1] for v in values[:8]])
    print([round(v / 4) for v in values[:8]])
    print([int(v / 4) for v in values[:8]])
    print([abs(v) ** 2 for v in values[:6]], [math.floor(v / 3) for v in values[:6]])
    print([math.ceil(v / 3) for v in values[:6]], round(math.sqrt(sum(v * v for v in values)), 4))
    print(round(2.5), round(3.5), round(-2.5), round(2.675, 2), round(1234, -2), round(-7.5))
    print(f"{math.pi:.5f} {math.e:10.3e} {1234567.891:,.2f} {-0.000012:g} {1e100:.3g} {100:e}")
    print(1 / 3, 2 / 3, 10 / 2, 7 // 2.0, -7 / 2, 2 ** -2, 10 ** 15, 1e16, 123456789.0 * 1e10)
    print(float("inf") > 10 ** 18, -float("inf"), math.isclose(0.1 + 0.2, 0.3), int("-0042"), int("ff", 16))
    print(str(3.0), repr("a'b"), str(None), str(True), float("2.5") + int("3"))
    evens = [v for v in values if v % 2 == 0]
    odds = [v for v in values if v not in evens]
    print(f"{len(evens)=} {len(odds)=}", all(v % 2 for v in odds), any(v > 49 for v in values))
    pairs = list(zip(evens, odds))
    print(len(pairs), [a * b for a, b in pairs][:6])
    lo, *middle, hi = sorted(values)
    print(lo, hi, len(middle), middle[len(middle) // 2])
    data = values[:]
    data.sort(key=abs)
    print(data[:8])
    data.reverse()
    data.insert(2, 999)
    data.pop()
    data.pop(0)
    data.remove(999)
    print(data[:8], len(data), data.index(data[5]), data.count(data[5]))
    del data[0]
    del data[-1]
    print(data == data[:], data[1:9:3], data[::-4], data[5:2:-1])
    print(sorted(values, key=lambda v: (v % 3, -v)))
    print(list(reversed(values))[:5], list(enumerate(values[:3], 1)) == [(1, values[0]), (2, values[1]), (3, values[2])])


def generator_report():
    def naturals():
        n = 0
        while True:
            n += 1
            yield n

    def take(source, count):
        for index, value in enumerate(source):
            if index >= count:
                return
            yield value

    def sieve():
        found = []
        for n in naturals():
            if n > 1 and all(n % p for p in found):
                found.append(n)
                yield n

    def pairs(source):
        previous = None
        for value in source:
            if previous is not None:
                yield (previous, value)
            previous = value

    primes = list(take(sieve(), 30))
    print(primes)
    print([b - a for a, b in pairs(primes)])
    print(sum(x * x for x in take(naturals(), 100)), "".join(str(p % 10) for p in primes))
    machine = sieve()
    print(next(machine), next(machine), next(machine))
    makers = [lambda x, i=i: x * i for i in range(5)]
    late = [lambda: i for i in range(5)]
    print([f(10) for f in makers], [f() for f in late])


def run_workshop(dungeon, start):
    print(" workshop ".center(60, "~"))
    dice_report("3d6+2", "d20", "2d4-1", "2d", "x", "1d1", "4 d 6", width=16)
    crafting_report()
    rune_report("The goblin guards the old bone bridge, so open the other door.")
    map_report(dungeon, start)
    sack_report(Rng(2024))
    numbers_report(Rng(77))
    generator_report()
