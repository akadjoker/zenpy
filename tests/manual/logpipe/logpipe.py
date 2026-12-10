import math
import os

# Log pipeline: synthetic server logs (with noise) -> parser -> generator stages -> sessions -> report.
# Runs the same in CPython and zen; every line printed is compared.

TRIALS = int(os.getenv("LOGPIPE_TRIALS") or "40")


class Rng:
    def __init__(self, seed):
        self.s = seed & 0x7FFFFFFF

    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s

    def below(self, n):
        return self.next() % n

    def pick(self, xs):
        return xs[self.below(len(xs))]

    def chance(self, pct):
        return self.below(100) < pct


class ParseError(Exception):
    def __init__(self, line_no, msg):
        Exception.__init__(self, "line %d: %s" % (line_no, msg))
        self.line_no = line_no
        self.msg = msg


class Record:
    def __init__(self, ts, level, user, action, ms, size, tags):
        self.ts = ts
        self.level = level
        self.user = user
        self.action = action
        self.ms = ms
        self.size = size
        self.tags = tags

    def __repr__(self):
        return "Record(%d %s %s %s %.1f %d %s)" % (self.ts, self.level, self.user, self.action, self.ms, self.size,
                                                   ",".join(sorted(self.tags)))

    def __eq__(self, other):
        if not isinstance(other, Record):
            return False
        return self.ts == other.ts and self.user == other.user and self.action == other.action

    def __lt__(self, other):
        if self.ts != other.ts:
            return self.ts < other.ts
        return self.user < other.user

    def __hash__(self):
        return hash(self.ts) ^ hash(self.user) ^ hash(self.action)


LEVELS = ["DEBUG", "INFO", "WARN", "ERROR"]
USERS = ["ana", "bruno", "carla", "duarte", "eva", "filipe", "gil", "helena"]
ACTIONS = ["login", "view", "search", "buy", "logout", "upload", "comment"]
TAGS = ["mobile", "web", "beta", "eu", "us", "slow", "cached"]


def make_line(rng, ts):
    """one log line, sometimes broken on purpose"""
    level = rng.pick(LEVELS)
    user = rng.pick(USERS)
    action = rng.pick(ACTIONS)
    ms = rng.below(5000) / 10.0
    size = rng.below(100000) - 500
    ntags = rng.below(4)
    tags = []
    for k in range(ntags):
        t = rng.pick(TAGS)
        if t not in tags:
            tags.append(t)
    pad = rng.pick(["", " ", "  ", "\t"])
    sign = rng.pick(["", "+", ""])
    parts = ["%d" % ts, level, "user=" + user, "action=" + action, "ms=%s%s%s" % (pad, sign, ms),
             "size=%s%d " % (pad, size)]
    if tags:
        parts.append("tags=" + ",".join(tags))
    if rng.chance(15):
        parts.append("msg=" + rng.pick(["ok", "a=b=c", "x y z", "retry later", ""]))
    line = " ".join(parts)
    r = rng.below(100)
    if r < 3:
        line = line.replace("ms=", "ms=x")
    elif r < 5:
        line = line.replace("user=", "usr=")
    elif r < 6:
        line = "garbage " + line
    elif r < 7:
        line = ""
    elif r < 8:
        line = "# comment " + line
    return line


def parse_line(line_no, line):
    s = line.strip()
    if s == "" or s.startswith("#"):
        return None
    head = s.split(None, 2)
    if len(head) < 3:
        raise ParseError(line_no, "short line")
    try:
        ts = int(head[0])
    except ValueError:
        raise ParseError(line_no, "bad timestamp %r" % head[0])
    level = head[1]
    if level not in LEVELS:
        raise ParseError(line_no, "bad level %r" % level)
    fields = {}
    rest = head[2]
    # msg= takes everything after it
    pos = rest.find("msg=")
    if pos >= 0:
        fields["msg"] = rest[pos + 4:]
        rest = rest[:pos]
    key = None
    for word in rest.split():
        if "=" in word:
            k, v = word.split("=", 1)
            fields[k] = v
            key = k
        elif key is not None:
            fields[key] = fields[key] + " " + word
    for need in ("user", "action", "ms", "size"):
        if need not in fields:
            raise ParseError(line_no, "missing " + need)
    try:
        ms = float(fields["ms"])
    except ValueError:
        raise ParseError(line_no, "bad ms %r" % fields["ms"])
    size = int(fields["size"])
    tags = set()
    if "tags" in fields:
        for t in fields["tags"].split(","):
            tags.add(t)
    rec = Record(ts, level, fields["user"], fields["action"], ms, size, tags)
    return rec


class Stage:
    """context manager that counts what passes through a pipeline stage"""

    def __init__(self, name, stats):
        self.name = name
        self.stats = stats
        self.seen = 0

    def __enter__(self):
        self.stats.append("open " + self.name)
        return self

    def __exit__(self, kind, value, tb):
        self.stats.append("close %s %d" % (self.name, self.seen))
        return False


def read_lines(text):
    n = 0
    for line in text.split("\n"):
        n += 1
        yield (n, line)


def parse_stage(pairs, errors, stats):
    with Stage("parse", stats) as st:
        for n, line in pairs:
            try:
                rec = parse_line(n, line)
            except ParseError as e:
                errors.append(e.msg)
                continue
            if rec is None:
                continue
            st.seen += 1
            yield rec


def level_filter(recs, minimum, stats):
    rank = {}
    for i, lv in enumerate(LEVELS):
        rank[lv] = i
    limit = rank[minimum]
    with Stage("level>=" + minimum, stats) as st:
        for r in recs:
            if rank[r.level] >= limit:
                st.seen += 1
                yield r


def take_until(recs, ts_limit, stats):
    with Stage("until", stats) as st:
        try:
            for r in recs:
                if r.ts > ts_limit:
                    # drain the stages above: an abandoned generator never runs its __exit__ in zen (by design)
                    for rest in recs:
                        pass
                    return
                st.seen += 1
                yield r
        finally:
            stats.append("finally until")


def dedupe(recs):
    seen = set()
    for r in recs:
        if r in seen:
            continue
        seen.add(r)
        yield r


def percentile(sorted_vals, p):
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * p / 100.0
    lo = int(math.floor(k))
    hi = int(math.ceil(k))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


class Histogram:
    def __init__(self, edges):
        self.edges = edges
        self.counts = [0 for e in range(len(edges) + 1)]

    def add(self, v):
        i = 0
        while i < len(self.edges) and v >= self.edges[i]:
            i += 1
        self.counts[i] += 1

    def __add__(self, other):
        h = Histogram(self.edges)
        for i in range(len(self.counts)):
            h.counts[i] = self.counts[i] + other.counts[i]
        return h

    def render(self, width):
        total = 0
        for c in self.counts:
            total += c
        out = []
        for i in range(len(self.counts)):
            if i == 0:
                label = "<%g" % self.edges[0]
            elif i == len(self.edges):
                label = ">=%g" % self.edges[-1]
            else:
                label = "%g-%g" % (self.edges[i - 1], self.edges[i])
            bar = 0
            if total:
                bar = self.counts[i] * width // total
            out.append("%s |%s %d" % (label.rjust(9), "#" * bar, self.counts[i]))
        return out


class Session:
    IDLE = 0
    ACTIVE = 1

    def __init__(self, user):
        self.user = user
        self.state = Session.IDLE
        self.start = 0
        self.actions = []
        self.closed = []

    def feed(self, r):
        if self.state == Session.IDLE:
            if r.action == "login":
                self.state = Session.ACTIVE
                self.start = r.ts
                self.actions = []
            return
        if r.action == "logout" or r.action == "login":
            self.closed.append([self.start, r.ts, len(self.actions)])
            self.state = Session.IDLE
            if r.action == "login":
                self.feed(r)
            return
        self.actions.append(r.action)

    def flush(self, ts):
        if self.state == Session.ACTIVE:
            self.closed.append([self.start, ts, len(self.actions)])
            self.state = Session.IDLE


def make_meter():
    count = 0
    worst = None

    def meter(r):
        nonlocal count, worst
        count += 1
        if worst is None or r.ms > worst.ms or (r.ms == worst.ms and r < worst):
            worst = r
        return count, worst

    return meter


TOTAL_ERRORS = 0


def note_errors(n):
    global TOTAL_ERRORS
    TOTAL_ERRORS += n
    return TOTAL_ERRORS


def top_k(items, k, key):
    """partial selection with a small heap kept as a sorted list"""
    best = []
    for it in items:
        kv = key(it)
        if len(best) < k:
            best.append([kv, it])
            best.sort(key=lambda p: p[0])
        elif kv > best[0][0]:
            best[0] = [kv, it]
            best.sort(key=lambda p: p[0])
    best.reverse()
    return [p[1] for p in best]


def strict_key(r):
    if r.size < 0:
        raise ValueError("negative size at %d" % r.ts)
    return r.size


def checksum(text):
    h = 2166136261
    for ch in text:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


def run_trial(seed, verbose):
    rng = Rng(seed)
    lines = []
    ts = 1000
    n = 60 + rng.below(140)
    for i in range(n):
        ts += rng.below(30)
        if rng.chance(5):
            ts -= rng.below(10)       # out of order
        lines.append(make_line(rng, ts))
        if rng.chance(4) and lines:
            lines.append(lines[-1])   # duplicated line
    text = "\n".join(lines)
    errors = []
    stats = []
    minimum = rng.pick(LEVELS[:3])
    limit = 1000 + n * rng.below(20)
    recs = list(dedupe(take_until(level_filter(parse_stage(read_lines(text), errors, stats), minimum, stats),
                                  limit, stats)))
    stats.append("records %d" % len(recs))
    note_errors(len(errors))
    out = []
    out.append("trial %d: lines %d records %d errors %d min %s limit %d" % (seed, len(lines), len(recs), len(errors),
                                                                           minimum, limit))
    if verbose:
        out.append("  stages: " + "; ".join(stats))
        kinds = {}
        for e in errors:
            word = e.split()[0] + " " + e.split()[1] if " " in e else e
            kinds[word] = kinds.get(word, 0) + 1
        for k in sorted(kinds):
            out.append("  error %-16s %d" % (k, kinds[k]))
    if not recs:
        return out
    recs.sort()
    by_user = {}
    for r in recs:
        by_user.setdefault(r.user, []).append(r)
    times = sorted([r.ms for r in recs])
    total_ms = 0.0
    for t in times:
        total_ms += t     # not sum(): CPython 3.12 compensates float sums, zen does not (documented)
    out.append("  ms p50 %.2f p90 %.2f p99 %.2f max %.1f mean %.3f" % (
        percentile(times, 50), percentile(times, 90), percentile(times, 99), times[-1], total_ms / len(times)))
    hist = Histogram([10, 50, 100, 250])
    for t in times:
        hist.add(t)
    total_hist = Histogram([10, 50, 100, 250])
    total_hist += hist
    total_hist += hist
    if verbose:
        for row in hist.render(30):
            out.append("  " + row)
    out.append("  hist2 " + " ".join([str(c) for c in total_hist.counts]))
    meter = make_meter()
    last = None
    for r in recs:
        last = meter(r)
    out.append("  meter %d worst %r" % (last[0], last[1]))
    sessions = {}
    for r in recs:
        if r.user not in sessions:
            sessions[r.user] = Session(r.user)
        sessions[r.user].feed(r)
    end = recs[-1].ts
    rows = []
    for u in sorted(sessions):
        s = sessions[u]
        s.flush(end)
        if s.closed:
            longest = sorted(s.closed, key=lambda c: (c[1] - c[0], c[2]), reverse=True)[0]
            rows.append([u, len(s.closed), longest[1] - longest[0], longest[2]])
    rows.sort(key=lambda row: (-row[1], row[0]))
    for row in rows[:4]:
        out.append("  session %-8s n=%d longest=%d actions=%d" % (row[0], row[1], row[2], row[3]))
    big = top_k(recs, 3, lambda r: r.size)
    out.append("  top size " + " ".join(["%s:%d" % (r.user, r.size) for r in big]))
    try:
        ordered = sorted(recs, key=strict_key)
        out.append("  strict sort ok %d" % len(ordered))
    except ValueError as e:
        out.append("  strict sort failed: %s" % e)
    tag_count = {}
    for r in recs:
        for t in r.tags:
            tag_count[t] = tag_count.get(t, 0) + 1
    tag_line = sorted(tag_count.items(), key=lambda kv: (-kv[1], kv[0]))
    out.append("  tags " + ", ".join(["%s=%d" % (k, v) for k, v in tag_line]))
    users_with = {}
    for t in TAGS:
        users_with[t] = set([r.user for r in recs if t in r.tags])
    both = users_with["mobile"] & users_with["web"]
    either = users_with["eu"] | users_with["us"]
    only = users_with["beta"] - users_with["cached"]
    out.append("  mobile&web %s  eu|us %d  beta-cached %s" % (sorted(both), len(either), sorted(only)))
    per_level = {}
    for r in recs:
        per_level[r.level] = per_level.get(r.level, 0.0) + r.ms
    keys = {}
    for lv in per_level:
        keys[LEVELS.index(lv)] = lv
        keys[float(LEVELS.index(lv))] = lv.lower()
    out.append("  level keys %d %s" % (len(keys), " ".join([keys[k] for k in sorted(keys)])))
    if verbose:
        for u in sorted(by_user)[:3]:
            acts = [r.action for r in by_user[u]]
            out.append("  %s: %s" % (u.ljust(7, "."), " ".join(acts[:8]).center(40, "-")))
    return out


def main():
    all_out = []
    for seed in range(1, TRIALS + 1):
        all_out += run_trial(seed * 7919, seed <= 3)
    for line in all_out:
        print(line)
    print("total parse errors %d" % TOTAL_ERRORS)
    print("lines %d checksum %08x" % (len(all_out), checksum("\n".join(all_out))))


main()
