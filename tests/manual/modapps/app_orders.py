# Orders of a small shop: grouping, running totals, discounts, a cached price rule.
from functools import reduce, lru_cache, partial
from itertools import groupby, accumulate, combinations, chain, islice, starmap, count
from operator import itemgetter, attrgetter, add, mul
from string import Template

PRICES = {"coffee": 7.5, "tea": 4.25, "cake": 12.0, "juice": 3.0, "bread": 2.4}
CLIENTS = ["Ana", "Bruno", "Carla", "David", "Eva"]


class Order:
    def __init__(self, number, client, item, qty, day):
        self.number = number
        self.client = client
        self.item = item
        self.qty = qty
        self.day = day


def make_orders(n):
    seed = 7
    names = sorted(PRICES)
    for number in islice(count(1000), n):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        a = seed >> 8
        yield Order(number, CLIENTS[a % 5], names[(a >> 3) % 5], 1 + (a >> 6) % 9, 1 + (a >> 9) % 7)


@lru_cache(maxsize=64)
def line_price(item, qty):
    total = PRICES[item] * qty
    if qty >= 6:
        total *= 0.9
    return round(total, 2)


orders = list(make_orders(2000))
rows = [[o.client, o.day, o.item, o.qty, line_price(o.item, o.qty)] for o in orders]

line = Template("$client: $lines lines, $units units, $total EUR (best day $day)")
by_client = sorted(rows, key=itemgetter(0, 1))
totals = []
for client, group in groupby(by_client, key=itemgetter(0)):
    mine = list(group)
    units = reduce(add, map(itemgetter(3), mine), 0)
    total = round(reduce(add, map(itemgetter(4), mine), 0.0), 2)
    days = [[day, round(sum([r[4] for r in same]), 2)] for day, same in groupby(mine, key=itemgetter(1))]
    best = max(days, key=itemgetter(1))
    totals.append([client, total])
    print(line.substitute(client=client, lines=len(mine), units=units, total="%.2f" % total, day=best[0]))

ranking = sorted(totals, key=itemgetter(1), reverse=True)
print("ranking:", ", ".join(["%s %.2f" % (c, t) for c, t in ranking]))

per_day = [0.0] * 7
for r in rows:
    per_day[r[1] - 1] += r[4]
running = list(accumulate(per_day))
print("running:", " ".join(["%.2f" % v for v in running]))
print("first day over half:", [i + 1 for i, v in enumerate(running) if v > running[-1] / 2][0])

# best pair of products to bundle, by the units they sold together per client and day
baskets = {}
for o in orders:
    baskets.setdefault((o.client, o.day), set()).add(o.item)
together = {}
for key in sorted(baskets):
    for a, b in combinations(sorted(baskets[key]), 2):
        together[(a, b)] = together.get((a, b), 0) + 1
top = sorted(together.items(), key=lambda kv: [-kv[1], kv[0][0], kv[0][1]])
for pair, n in islice(top, 3):
    print("bundle %s+%s: %d times" % (pair[0], pair[1], n))

big = sorted([o for o in orders if o.qty == 9], key=attrgetter("client", "number"))
print("big orders:", len(big), [o.number for o in big[:5]])
cents = partial(mul, 100)
print("cents of first three:", list(starmap(lambda item, qty: round(cents(line_price(item, qty))),
                                             [[o.item, o.qty] for o in orders[:3]])))
print("all items:", sorted(set(chain.from_iterable([[o.item] for o in orders]))))
