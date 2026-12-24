# A web server log analyser: fields by named groups, dates rewritten by a function in sub, split, Counter.
#   app_re_logs.py [lines]
import re
import sys
from collections import Counter

HOSTS = ["10.0.0.%d" % i for i in range(1, 9)] + ["2001:db8::%x" % i for i in range(10, 13)]
PATHS = ["/", "/login", "/api/items?id=%d&sort=nome", "/relatório/março?página=%d", "/static/app.js", "/busca?q=pão+de+ló&n=%d"]
AGENTS = ["Mozilla/5.0 (X11; Linux x86_64) Firefox/128.0", "curl/8.5.0", "Robô de João/1.2 (+http://exemplo.pt/robô)"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def write_log(name, count):
    out = []
    for i in range(count):
        path = PATHS[(i * 7 + i // 5) % len(PATHS)]
        if "%d" in path:
            path = path % (i * 31 % 997)
        status = 200
        if i % 17 == 3:
            status = 404
        elif i % 41 == 7:
            status = 500
        size = "-" if status == 500 else str(i * 7919 % 50000)
        user = "-" if i % 3 else ["ana", "zé", "luís"][i % 7 % 3]
        when = "%02d/%s/2024:%02d:%02d:%02d +0100" % (i % 28 + 1, MONTHS[i // 200 % 12], i // 60 % 24, i % 60, i * 13 % 60)
        out.append('%s - %s [%s] "%s %s HTTP/1.1" %d %s "-" "%s"' % (
            HOSTS[i * i % len(HOSTS)], user, when, "POST" if i % 6 == 0 else "GET", path, status, size, AGENTS[i % 3]))
        if i % 500 == 250:
            out.append("### linha estragada %d ###" % i)
    f = open(name, "w")
    f.write("\n".join(out) + "\n")
    f.close()


LINE = re.compile(r'''
    (?P<host>\S+) \s \S+ \s (?P<user>\S+) \s        # who
    \[ (?P<when>[^\]]+) \] \s                       # when
    "(?P<method>[A-Z]+) \s (?P<path>[^"\s]+) (?: \s HTTP/(?P<version>\d\.\d) )? " \s
    (?P<status>\d{3}) \s (?P<size>\d+|-)
    (?: \s "(?P<referrer>[^"]*)" \s "(?P<agent>[^"]*)" )? $
''', re.VERBOSE)
DATE = re.compile(r"(\d{2})/([A-Z][a-z]{2})/(\d{4}):(\d{2}:\d{2}:\d{2}) ([+-]\d{2})(\d{2})")


def rows(counter):
    # a pair prints as a list in both languages
    return [[k, counter[k]] for k in sorted(counter)]


def iso(m):
    return "%s-%02d-%sT%s%s:%s" % (m.group(3), MONTHS.index(m.group(2)) + 1, m.group(1), m.group(4), m.group(5), m[6])


count = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
write_log("access_re.log", count)
f = open("access_re.log")
lines = f.read().split("\n")
f.close()

statuses = Counter()
hours = Counter()
hosts = Counter()
params = Counter()
agents = Counter()
total = 0
bad = []
samples = []
for number, line in enumerate(lines):
    if not line:
        continue
    m = LINE.fullmatch(line)
    if m is None:
        bad.append(number)
        continue
    when = DATE.sub(iso, m["when"])
    d = m.groupdict()
    statuses[d["status"]] += 1
    hours[when[11:13]] += 1
    hosts[re.sub(r"\d+$", "N", d["host"])] += 1
    if d["size"] != "-":
        total += int(d["size"])
    parts = re.split(r"[/?&=]+", d["path"])
    for name in re.findall(r"[?&]([^=&]+)=", d["path"]):
        params[name] += 1
    agents[re.split(r"[/ (]", d["agent"], maxsplit=1)[0]] += 1
    if number % (count // 12) == 0:
        samples.append([when, d["method"], parts, d["user"], m.lastgroup])

print("lines", len(lines), "bad", len(bad), bad[:3])
print("statuses", rows(statuses))
print("hours", rows(hours)[:6])
print("hosts", rows(hosts))
print("params", rows(params))
print("agents", rows(agents))
print("bytes", total)
for s in samples:
    print(s[0], s[1], " | ".join(s[2]), s[3], s[4])
text = "\n".join(lines)
print("errors by month", rows(Counter(re.findall(r'^.*?\[\d+/(\w+)/.*?" 500 ', text, re.M))))
print("masked", re.subn(r"\b10(?:\.\d+){3}\b", "x.x.x.x", text)[1])
