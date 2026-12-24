"""Statistics over a finished run and a visit to town."""
import json
import math

from items import Armor, Item, Potion, Weapon
from town import Interpreter, Money, Quest, Shop

SCRIPT = """
show purse
buy healing potion 2          # two of them
buy long sword
buy long sword
buy chain mail
buy golden crown
sell healing potion haggle=0.2
sell healing potion
sell healing potion
quest rat_catcher rat:3 goblin:1
quest deep_hunter troll:2
accept rat_catcher
accept missing_quest
kill rat 2
kill goblin
kill rat 5
kill troll
show quests
show bag
dance wildly
buy
kill rat many
show
"""


def mean(values):
    return sum(values) / len(values) if values else 0.0


def median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def stdev(values):
    if len(values) < 2:
        return 0.0
    average = mean(values)
    return math.sqrt(sum((v - average) ** 2 for v in values) / (len(values) - 1))


def histogram(values, bins=5, width=30):
    low, high = min(values), max(values)
    size = (high - low) / bins or 1
    counts = [0] * bins
    for value in values:
        counts[min(bins - 1, int((value - low) / size))] += 1
    peak = max(counts)
    for index, count in enumerate(counts):
        left = low + index * size
        print(f"{left:8.2f} - {left + size:8.2f} | {'*' * (count * width // peak):<{width}} {count}")


def damage_report(events):
    dealt = {}
    received = {}
    for _, kind, text in events:
        if kind != "hit":
            continue
        who, rest = text.split(" hits ")
        target, amount = rest.rsplit(" for ", 1)
        dealt.setdefault(who, []).append(int(amount))
        received.setdefault(target, []).append(int(amount))
    print(f"{'who':<8}|{'hits':>5}|{'total':>6}|{'mean':>7}|{'med':>5}|{'sd':>6}|{'max':>4}")
    for who in sorted(dealt, key=lambda name: (-sum(dealt[name]), name)):
        values = dealt[who]
        print(f"{who:<8}|{len(values):5d}|{sum(values):6d}|{mean(values):7.3f}|"
              f"{median(values):5}|{stdev(values):6.2f}|{max(values):4}")
    takers = {name: sum(values) for name, values in received.items()}
    print("received:", takers)
    worst = max(takers.items(), key=lambda pair: pair[1])
    print("most hurt: %s (%d), share %5.1f%%" % (worst[0], worst[1], 100 * worst[1] / sum(takers.values())))
    every = [v for values in dealt.values() for v in values]
    if every:
        histogram(every)
    attackers, targets = set(dealt), set(received)
    print("both sides:", sorted(attackers & targets))
    print("only attack:", sorted(attackers - targets), "only take:", sorted(targets - attackers))
    print("all:", sorted(attackers | targets), "xor:", sorted(attackers ^ targets))


def timeline(events, bucket=50):
    buckets = {}
    for turn, kind, _ in events:
        buckets.setdefault((turn // bucket) * bucket, {}).setdefault(kind, 0)
        buckets[(turn // bucket) * bucket][kind] += 1
    for start in sorted(buckets):
        inner = buckets[start]
        top = sorted(inner.items(), key=lambda kv: kv[1], reverse=True)[:3]
        print(f"[{start:>4},{start + bucket:>4}) total={sum(inner.values()):3d}",
              *[f"{name}:{count}" for name, count in top])
    return {str(k): v for k, v in buckets.items()}


def heatmap(positions, width, height, cell=8):
    grid = [[0 for _ in range(width // cell)] for _ in range(height // cell + 1)]
    for x, y in positions:
        grid[y // cell][x // cell] += 1
    shades = " .:-=+*#%@"
    peak = max(max(row) for row in grid) or 1
    for row in grid:
        print("|" + "".join(shades[min(len(shades) - 1, n * len(shades) // (peak + 1))] * 2 for n in row) + "|")
    transposed = [list(column) for column in zip(*grid)]
    print("columns:", [sum(column) for column in transposed])
    print("rows:", [sum(row) for row in grid][::-1])


def town_visit(gold):
    print(" town ".center(60, "-"))
    shop = Shop("The Rusty Flask",
                healing_potion=(lambda: Potion("healing potion", "heal", 18), 3),
                long_sword=(lambda: Weapon("long sword", 5, value=25), 1),
                chain_mail=(lambda: Armor("chain mail", 3, weight=9.0, value=30), 2))
    for key in sorted(shop.stock):
        print(f"  {key.title():<16}{str(shop.price(key)):>12}")
    visit = Interpreter(shop, Money.of(gold=1, silver=gold))
    for line in visit.run(SCRIPT):
        print(line)
    print("history:", ",".join(visit.history))
    print("shop calls:", shop.calls)
    for entry in shop.ledger:
        kind, ticket, name, quantity, total = entry
        print(f"  #{ticket} {kind:4} {quantity}x {name:<16} {total}")
    balance = Money()
    for *_, total in shop.ledger:
        balance = balance + total
    print("balance:", balance, repr(balance), bool(balance), bool(Money()))
    print("same:", Money(100) == Money.of(silver=1), Money(1) != Money(2), -Money(250))
    amounts = [Money(50), Money(7), Money(12345), Money(0)]
    print(sorted(amounts), max(amounts), min(amounts))
    print(len({Money(1), Money(1), Money(2)}))
    summary = {
        "shop": shop.name,
        "purse": visit.purse.copper,
        "stock": {key: count for key, (_, count) in shop.stock.items()},
        "quests": [{"title": q.title, "state": q.state, "ratio": q.ratio(), "goals": q.goals}
                   for q in visit.quests.values()],
        "bag": [item.to_dict() for item in visit.bag],
        "flags": [True, False, None, 1.5, -3, 0.1 + 0.2, 1e20, 1e-7, 12345678.9],
        "quote": 'say "hi"\n\ttab \\ end',
    }
    text = json.dumps(summary)
    print(text)
    print(json.dumps(json.loads(text), indent=4, sort_keys=True) == json.dumps(summary, indent=4, sort_keys=True))
    print(json.dumps(summary["quests"]))  # zen: no separators=


def analyse(game):
    print(" chronicle ".center(60, "-"))
    damage_report(game.events)
    table = timeline(game.events)
    print(json.dumps(table, sort_keys=True))
    visited = []
    for turn, kind, text in game.events:
        if (position := len(visited)) < 5 and kind == "pickup":
            visited.append((turn, text[len("picks up "):]))  # zen: no str.removeprefix
    print([f"{turn}:{name}" for turn, name in visited])
    monsters = game.monsters
    by_type = {}
    for monster in monsters:
        by_type.setdefault(type(monster).__name__, []).append(monster.hp)
    print(by_type)
    print(any(hp > 5 for hps in by_type.values() for hp in hps))
    positions = [m.pos for m in monsters] + list(game.loot) + [game.hero.pos, game.stairs]
    heatmap(positions, game.dungeon.width, game.dungeon.height)
    town_visit(game.hero.gold)
