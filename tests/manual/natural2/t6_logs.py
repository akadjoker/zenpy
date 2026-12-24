"""Log and CSV analytics."""
import csv
import statistics
from collections import Counter, defaultdict, namedtuple
from datetime import datetime
from itertools import groupby
from operator import itemgetter

LEVELS = ["DEBUG", "INFO", "WARN", "ERROR"]
USERS = ["ana", "bob", "carl", "dina", "eve"]
PATHS = ["/", "/login", "/cart", "/api/items", "/api/users", "/help"]

Entry = namedtuple("Entry", ["when", "level", "user", "path", "status", "ms"])


def lcg(seed):
    while True:
        seed = (seed * 1103515245 + 12345) % (1 << 31)
        yield seed >> 8


def make_log(n, seed=5):
    gen = lcg(seed)
    lines = []
    minute = 0
    for i in range(n):
        minute += next(gen) % 37
        day = 1 + minute // 1440
        hh, mm = divmod(minute % 1440, 60)
        level = LEVELS[min(next(gen) % 6, 3)]
        user = USERS[next(gen) % len(USERS)]
        path = PATHS[next(gen) % len(PATHS)]
        status = [200, 200, 200, 302, 404, 500][next(gen) % 6]
        ms = 5 + next(gen) % 900
        lines.append(f"2026-03-{day:02d}T{hh:02d}:{mm:02d} {level:5} user={user} path={path} status={status} time={ms}ms")
    lines.insert(7, "garbage line here")
    lines.insert(19, "")
    return "\n".join(lines) + "\n"


def parse(text):
    entries, bad = [], []
    for number, line in enumerate(text.splitlines(), 1):
        parts = line.split()
        if len(parts) != 6 or not parts[2].startswith("user="):
            bad.append((number, line))
            continue
        d = {"when": parts[0], "level": parts[1]}
        for part in parts[2:]:
            key, _, value = part.partition("=")
            d[key] = value
        entries.append(Entry(d["when"], d["level"], d["user"], d["path"],
                             int(d["status"]), int(d["time"][:-2])))
    return entries, bad


def pairs(items):
    return "[" + ", ".join(["(%r, %d)" % (k, v) for k, v in items]) + "]"


def percentile(values, p):
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def summarize(entries):
    by_user = defaultdict(list)
    for e in entries:
        by_user[e.user].append(e)
    rows = []
    for user, items in by_user.items():
        times = [e.ms for e in items]
        rows.append({
            "user": user,
            "requests": len(items),
            "errors": sum(e.status >= 500 for e in items),
            "mean": statistics.mean(times),
            "median": statistics.median(times),
            "stdev": statistics.stdev(times) if len(times) > 1 else 0.0,
            "paths": len({e.path for e in items}),
        })
    rows.sort(key=lambda r: (-r["errors"], -r["requests"], r["user"]))
    return rows


class Buffer:
    def __init__(self, text=""):
        self.text = text

    def write(self, part):
        self.text += part
        return len(part)

    def getvalue(self):
        return self.text

    def __iter__(self):
        return iter(self.text.splitlines(True))


def to_csv(rows):
    buffer = Buffer()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: (round(v, 2) if isinstance(v, float) else v) for k, v in row.items()})
    return buffer.getvalue()


SALES_CSV = '''date,region,product,qty,price,note
2026-01-03,north,widget,4,2.50,
2026-01-05,south,gadget,1,13.00,"rush, fragile"
2026-02-11,north,gadget,7,12.50,repeat
2026-02-12,east,widget,12,2.25,"said ""urgent"""
2026-02-28,south,doohickey,3,7.75,
2026-03-01,west,widget,9,2.50,new
2026-03-15,north,doohickey,2,8.00,
2026-03-20,east,gadget,5,12.00,repeat
'''


def analyze_sales():
    reader = csv.DictReader(Buffer(SALES_CSV))
    sales = []
    for row in reader:
        row["qty"] = int(row["qty"])
        row["price"] = float(row["price"])
        row["total"] = row["qty"] * row["price"]
        row["month"] = datetime.strptime(row["date"], "%Y-%m-%d").strftime("%b")
        sales.append(row)
    sales.sort(key=itemgetter("region", "date"))
    for region, group in groupby(sales, key=itemgetter("region")):
        group = list(group)
        total = sum(map(itemgetter("total"), group))
        products = ", ".join(sorted(set(s["product"] for s in group)))
        print("%-6s|%3d|%9.2f| %s" % (region, len(group), total, products))
    months = defaultdict(float)
    for s in sales:
        months[s["month"]] += s["total"]
    print({k: months[k] for k in months})
    print([s["note"] for s in sales if s["note"]])
    best = sorted(sales, key=lambda s: (s["total"], s["date"]), reverse=True)[:3]
    for s in best:
        print("{date} {region:>6} {product:<10}{total:>8.2f}".format(**s))
    first = datetime.strptime(min(s["date"] for s in sales), "%Y-%m-%d")
    last = datetime.strptime(max(s["date"] for s in sales), "%Y-%m-%d")
    print("span:", (last - first).days, "days;", first.strftime("%d/%m/%Y"), last.weekday())


def main():
    text = make_log(400)
    entries, bad = parse(text)
    print(f"parsed {len(entries)} entries, {len(bad)} bad")
    for number, line in bad:
        print(f"  line {number}: {line!r}")
    print(entries[0])
    print(entries[-1]._asdict())

    levels = Counter(e.level for e in entries)
    print(levels)
    for level in LEVELS:
        share = levels[level] / len(entries)
        print(f"{level:<6}{levels[level]:>4} {share:7.2%} {'#' * int(share * 40)}")

    rows = summarize(entries)
    header = "{:<6}{:>5}{:>5}{:>9}{:>8}{:>8}{:>3}".format("user", "req", "err", "mean", "median", "stdev", "p")
    print(header)
    print("-" * len(header))
    for r in rows:
        print("{user:<6}{requests:>5}{errors:>5}{mean:>9.2f}{median:>8.1f}{stdev:>8.2f}{paths:>3}".format(**r))
    print(to_csv(rows), end="")

    per_path = defaultdict(list)
    for e in entries:
        per_path[e.path].append(e.ms)
    for path, times in sorted(per_path.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        print(f"{path!s:<12} n={len(times):3} p50={percentile(times, 50):6.1f} p95={percentile(times, 95):6.1f} max={max(times)}")

    days = sorted({e.when[:10] for e in entries})
    print("days:", len(days), days[:3], days[-3:], days[::4])
    errors_by_day = {d: [e for e in entries if e.when.startswith(d) and e.status == 500] for d in days}
    worst = max(errors_by_day, key=lambda d: len(errors_by_day[d]))
    print("worst day:", worst, len(errors_by_day[worst]))

    hour_hist = Counter(int(e.when.split("T")[1][:2]) for e in entries)
    for hour, count in sorted(hour_hist.items())[:8]:
        print(str(hour).zfill(2) + "h", "*" * count)

    a = {e.user for e in entries if e.status == 404}
    b = {e.user for e in entries if e.path == "/cart" and e.level == "ERROR"}
    print(sorted(a & b), sorted(a - b), sorted(a | b), sorted(a ^ b), a >= b)

    slow = sorted([e for e in entries if e.ms > 880], key=lambda e: e.ms, reverse=True)
    for e in slow[:5]:
        print("slow: %(path)s %(ms)d" % e._asdict(), e.when.replace("T", " "))

    words = Counter("".join(e.path for e in entries[:50]).replace("/", " ").split())
    print(pairs(words.most_common(3)))
    ids = [w[5:] for w in text[:600].split() if w.startswith("user=")]
    print(ids)
    first_line = text.splitlines()[0]
    print(first_line[8:10] + "/" + first_line[5:7] + "/" + first_line[:4] + first_line[10:])
    key = lambda e: e.when[:10]
    print(pairs([(d, len(list(g))) for d, g in groupby(entries, key)][:5]))
    analyze_sales()


main()
