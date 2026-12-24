# A log analyser: Counter, defaultdict(list), namedtuple, and its own progress logged to a file.
import logging
from collections import Counter, defaultdict, namedtuple, OrderedDict
from datetime import datetime, timedelta

Entry = namedtuple("Entry", "when host method path status ms")

HOSTS = ["10.0.0.%d" % i for i in range(1, 8)]
PATHS = ["/", "/login", "/api/items", "/api/items/42", "/static/app.js", "/relatório"]


def make_lines():
    lines = []
    when = datetime(2024, 2, 28, 23, 30)
    for i in range(400):
        when += timedelta(seconds=(i * 37) % 60 + 1)
        status = 200
        if i % 13 == 0:
            status = 404
        elif i % 29 == 0:
            status = 500
        method = "POST" if i % 7 == 0 else "GET"
        lines.append(" ".join([when.strftime("%Y-%m-%dT%H:%M:%S"), HOSTS[(i * i) % 7], method,
                               PATHS[(i * 5 + i // 9) % 6], str(status), str((i * 91) % 750 + 3)]))
    lines.insert(50, "garbage line")
    lines.insert(200, "2024-02-30T00:00:00 10.0.0.1 GET / 200 1")
    return lines


def parse(lines, log):
    for number, line in enumerate(lines, 1):
        parts = line.split()
        if len(parts) != 6:
            log.warning("line %d: %d fields, expected 6: %r", number, len(parts), line)
            continue
        try:
            when = datetime.fromisoformat(parts[0])
        except ValueError as e:
            log.error("line %d: %s", number, e)
            continue
        yield Entry(when, parts[1], parts[2], parts[3], int(parts[4]), int(parts[5]))


logging.basicConfig(filename="analyser.log", filemode="w", level=logging.DEBUG,
                    format="%(levelname)-7s %(name)s: %(message)s")
log = logging.getLogger("analyser.parse")
logging.getLogger("analyser").info("start")

entries = list(parse(make_lines(), log))
log.debug("%(good)d good of %(all)d", {"good": len(entries), "all": 402})

status = Counter(e.status for e in entries) if False else Counter([e.status for e in entries])
paths = Counter([e.path for e in entries])
by_host = defaultdict(list)
by_day = OrderedDict()
for e in entries:
    by_host[e.host].append(e)
    day = e.when.date()
    by_day[day] = by_day.get(day, 0) + 1

print(len(entries), "entries;", status.total(), "counted")
print(status)
for path, n in paths.most_common(3):
    print(f"{path:<16}{n:>4}")
for host in sorted(by_host):
    mine = by_host[host]
    slow = max(mine, key=lambda e: e.ms)
    when, _, method, path, code, ms = slow
    errors = Counter([e.status for e in mine if e.status >= 400])
    print(f"{host:<9} {len(mine):>3} requests, {sum(e.ms for e in mine) / len(mine):7.2f} ms,"
          f" slowest {method} {path} {code} {ms} ms at {when:%d/%m %H:%M}; {errors}")
for day, n in by_day.items():
    print(day, day.strftime("%A"), n)
first = entries[0]
last = entries[-1]
print("span", last.when - first.when, (last.when - first.when).total_seconds())
print(first)
print(first._replace(status=201).status, first.status, first[4], len(first), Entry._fields[1])
server_errors = [e for e in entries if e.status == 500]
for e in server_errors[:3]:
    log.critical("500 on %s from %s", e.path, e.host)
logging.getLogger("analyser").info("done, %d server errors", len(server_errors))

with open("analyser.log", encoding="utf-8") as f:
    text = f.read()
print(text, end="")
levels = Counter([line.split()[0] for line in text.splitlines()])
print(sorted(levels.items(), key=lambda kv: kv[0]) == sorted(levels.items()), levels["CRITICAL"], levels["NOPE"])
