# Temperatures of four rooms over two weeks: a statistics report.
import statistics
import itertools
import operator
from string import Template, capwords

ROOMS = ["server room", "open office", "warehouse north", "lab"]
BASE = [19.0, 21.5, 14.0, 20.0]


def readings(room, days):
    seed = 11 + room
    for day in range(days):
        for hour in range(0, 24, 3):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            noise = ((seed >> 7) % 61 - 30) / 10
            yield [room, day, hour, round(BASE[room] + noise + (2.0 if 9 <= hour <= 17 else 0.0), 1)]


data = list(itertools.chain.from_iterable([readings(r, 14) for r in range(4)]))
header = Template("== $room ($n readings) ==")
means = []
for room, group in itertools.groupby(data, key=operator.itemgetter(0)):
    values = [g[3] for g in group]
    print(header.substitute(room=capwords(ROOMS[room]), n=len(values)))
    print("  mean %s  fmean %s  median %s" % (statistics.mean(values), statistics.fmean(values), statistics.median(values)))
    print("  low/high median", statistics.median_low(values), statistics.median_high(values))
    print("  stdev %s  variance %s" % (statistics.stdev(values), statistics.variance(values)))
    print("  pstdev %s  pvariance %s" % (statistics.pstdev(values), statistics.pvariance(values)))
    print("  quartiles", statistics.quantiles(values))
    print("  deciles", statistics.quantiles(values, n=10, method="inclusive"))
    print("  mode", statistics.mode(values), "multimode", statistics.multimode(values))
    means.append(statistics.mean(values))

daily = []
for key, group in itertools.groupby(data, key=operator.itemgetter(0, 1)):
    daily.append([key[0], key[1], statistics.fmean([g[3] for g in group])])
worst = max(daily, key=operator.itemgetter(2))
print("warmest day: room %d day %d %.3f" % (worst[0], worst[1], worst[2]))
print("mean of room means:", statistics.mean(means), "spread:", statistics.pstdev(means))
counts = [len(list(g)) for k, g in itertools.groupby([d[2] > 18 for d in daily])]
print("runs of days over 18:", counts)
try:
    statistics.stdev([means[0]])
except statistics.StatisticsError as e:
    print("error:", e)
