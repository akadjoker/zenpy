"""Analyses a web server log: status codes, slow pages, error bursts, sessions."""
import re
from collections import Counter, OrderedDict, namedtuple
from datetime import datetime, timedelta

LINE = re.compile(
    r"""
    (?P<ip>\d{1,3}(?:\.\d{1,3}){3})\s-\s
    (?P<user>\S+)\s
    \[(?P<when>[^\]]+)\]\s
    "(?P<method>[A-Z]+)\s(?P<path>\S+)\sHTTP/[\d.]+"\s
    (?P<status>\d{3})\s
    (?P<size>\d+|-)\s
    (?P<ms>\d+)ms
    """,
    re.VERBOSE,
)

Entry = namedtuple("Entry", "ip user when method path status size ms")

SAMPLE = """\
10.0.0.1 - ana [24/Dec/2026:10:00:01 +0000] "GET /index.html HTTP/1.1" 200 5120 12ms
10.0.0.2 - - [24/Dec/2026:10:00:02 +0000] "GET /login HTTP/1.1" 200 812 8ms
10.0.0.2 - rui [24/Dec/2026:10:00:09 +0000] "POST /login HTTP/1.1" 302 - 95ms
10.0.0.3 - - [24/Dec/2026:10:00:10 +0000] "GET /shop/item/42?ref=mail HTTP/1.1" 200 20480 310ms
this line is garbage
10.0.0.3 - - [24/Dec/2026:10:00:11 +0000] "GET /shop/item/43 HTTP/1.1" 404 128 5ms
10.0.0.1 - ana [24/Dec/2026:10:01:40 +0000] "GET /shop/item/42 HTTP/1.1" 200 20480 275ms
10.0.0.4 - - [24/Dec/2026:10:02:00 +0000] "GET /api/orders/1001 HTTP/2.0" 500 64 1500ms
10.0.0.4 - - [24/Dec/2026:10:02:01 +0000] "GET /api/orders/1001 HTTP/2.0" 500 64 1480ms
10.0.0.4 - - [24/Dec/2026:10:02:03 +0000] "GET /api/orders/1002 HTTP/2.0" 503 64 2000ms

10.0.0.1 - ana [24/Dec/2026:10:45:00 +0000] "DELETE /cart/7 HTTP/1.1" 204 0 33ms
10.0.0.2 - rui [24/Dec/2026:10:46:00 +0000] "GET /index.html HTTP/1.1" 304 0 3ms
"""


def parse(lines):
    """Yields an Entry for each good line; the last value is the number of bad ones."""
    bad = 0
    for line in lines:
        line = line.strip()
        if not line:
            continue
        m = LINE.match(line)
        if m is None:
            bad += 1
            continue
        fields = m.groupdict()
        yield Entry(
            fields["ip"],
            None if fields["user"] == "-" else fields["user"],
            datetime.strptime(fields["when"], "%d/%b/%Y:%H:%M:%S %z"),
            fields["method"],
            fields["path"].partition("?")[0],
            int(fields["status"]),
            0 if fields["size"] == "-" else int(fields["size"]),
            int(fields["ms"]),
        )
    return bad


def normalise(path):
    return re.sub(r"/\d+", lambda m: "/{" + "n" * min(1, len(m.group())) + "}", path)


def percentile(values, q):
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def human(size):
    for unit in ("B", "KB", "MB"):
        if size < 1024 or unit == "MB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{size} {unit}"
        size /= 1024


def bursts(entries, window=timedelta(seconds=5), least=3):
    errors = [e for e in entries if e.status >= 500]
    start = 0
    for end, entry in enumerate(errors):
        while entry.when - errors[start].when > window:
            start += 1
        if end - start + 1 >= least:
            yield errors[start].when, entry.when, end - start + 1


def sessions(entries, gap=timedelta(minutes=30)):
    open_sessions, done = OrderedDict(), []
    for e in entries:
        key = (e.ip, e.user)
        current = open_sessions.get(key)
        if current and e.when - current[-1].when <= gap:
            current.append(e)
        else:
            if current:
                done.append(current)
            open_sessions[key] = [e]
    return done + list(open_sessions.values())


def collect(generator):
    items = []
    while True:
        try:
            items.append(next(generator))
        except StopIteration as stop:
            return items, stop.value


def main():
    entries, bad = collect(parse(SAMPLE.splitlines()))
    print(f"{len(entries)} requests, {bad} bad line{'s' if bad != 1 else ''}")

    by_status = Counter(e.status for e in entries)
    for status, count in by_status.most_common(3):
        print(f"  {status}: {'#' * count} {count}")
    classes = Counter()
    classes.update(f"{e.status // 100}xx" for e in entries)
    print(dict(sorted(classes.items())))

    times = {}
    for e in entries:
        times.setdefault(normalise(e.path), []).append(e.ms)
    slowest = sorted(times.items(), key=lambda item: max(item[1]), reverse=True)[:3]
    for path, values in slowest:
        print(f"{path:<20} n={len(values)} p50={percentile(values, .5):.1f} p95={percentile(values, .95):.1f}")

    print("sent", human(sum(e.size for e in entries)))
    for first, last, count in bursts(entries):
        print(f"burst of {count} errors from {first:%H:%M:%S} to {last:%H:%M:%S}, {(last - first).total_seconds():.0f}s")

    for session in sessions(entries):
        first, *_, last = session if len(session) > 1 else session * 2
        who = first.user or "anonymous"
        print(f"{first.ip:<10} {who:<10} {len(session)} hits, {last.when - first.when}")

    print(entries[0])
    print(entries[0]._replace(ms=99).ms, entries[0]._asdict()["method"], Entry._fields[:2])
    methods = {e.method for e in entries}
    print(sorted(methods), "DELETE" in methods)
    emails = re.findall(r"[\w.]+@[\w.]+\.\w{2,}", "write to a.b@x.org, or c@y.co.uk; not @z")
    print(emails, re.split(r"[;,]\s*", "a, b;c,d"))


if __name__ == "__main__":
    main()
