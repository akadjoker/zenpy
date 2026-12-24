"""Discrete event scheduler: heapq, generators, dataclasses."""
import heapq
import itertools
class deque:
    def __init__(self, items=()):
        self.items = list(items)

    def append(self, item):
        self.items.append(item)

    def popleft(self):
        return self.items.pop(0)

    def __len__(self):
        return len(self.items)

    def __iter__(self):
        return iter(self.items)



def randoms(seed):
    state = seed
    while True:
        state = (state * 1664525 + 1013904223) % 4294967296
        yield state / 4294967296


class Event:
    def __init__(self, time, priority, seq, kind="arrive", payload=None):
        self.time = time
        self.priority = priority
        self.seq = seq
        self.kind = kind
        self.payload = payload if payload is not None else {}

    def key(self):
        return [self.time, self.priority, self.seq]

    def __lt__(self, other):
        return self.key() < other.key()

    def __repr__(self):
        return "Event(time=%r, priority=%r, seq=%r, kind=%r, payload=%r)" % (
            self.time, self.priority, self.seq, self.kind, self.payload)


class Job:
    def __init__(self, name, duration, priority=2, deps=None, started=None, finished=None):
        self.name = name
        self.duration = duration
        self.priority = priority
        self.deps = deps if deps is not None else []
        self.started = started
        self.finished = finished

    def done(self):
        return self.finished is not None

    def __repr__(self):
        return "Job(name=%r, duration=%r, priority=%r, deps=%r, started=%r, finished=%r)" % (
            self.name, self.duration, self.priority, self.deps, self.started, self.finished)


def asdict(j):
    return {"name": j.name, "duration": j.duration, "priority": j.priority, "deps": j.deps,
            "started": j.started, "finished": j.finished}


def replace(j, name, duration):
    return Job(name, duration, j.priority, j.deps, j.started, j.finished)


class Point:
    def __init__(self, x=0, y=0):
        self.x = x
        self.y = y

    def __add__(self, other):
        return Point(self.x + other.x, self.y + other.y)

    def __eq__(self, other):
        return self.x == other.x and self.y == other.y

    def __hash__(self):
        return self.x * 1000 + self.y

    def __repr__(self):
        return "Point(x=%d, y=%d)" % (self.x, self.y)


def tup(t):
    return "(" + ", ".join([repr(v) for v in t]) + ")"


def pairs(items):
    return "[" + ", ".join([tup(t) for t in items]) + "]"


def take(n, iterable):
    return list(itertools.islice(iterable, n))


def chunked(seq, size):
    it = iter(seq)
    while True:
        chunk = tuple(itertools.islice(it, size))
        if not chunk:
            return
        yield chunk


def pairwise(iterable):
    a, b = itertools.tee(iterable)
    next(b, None)
    return zip(a, b)


def unique(iterable):
    seen = set()
    for item in iterable:
        if item not in seen:
            seen.add(item)
            yield item


def roundrobin(*iterables):
    queue = deque([iter(x) for x in iterables])
    while queue:
        it = queue.popleft()
        try:
            yield next(it)
        except StopIteration:
            continue
        queue.append(it)


class RunningAverage:
    def __init__(self):
        self.total = 0.0
        self.count = 0

    def send(self, value):
        self.total += value
        self.count += 1
        return self.total / self.count


class Scheduler:
    def __init__(self, workers):
        self.queue = []
        self.counter = itertools.count()
        self.now = 0.0
        self.idle = deque(f"w{i}" for i in range(1, workers + 1))
        self.jobs = {}
        self.waiting = []
        self.trace = []
        self.busy_time = {w: 0 for w in self.idle}

    def push(self, delay, kind, priority=0, **payload):
        event = Event(self.now + delay, priority, next(self.counter), kind, payload)
        heapq.heappush(self.queue, event)
        return event

    def submit(self, job, at):
        if job.name in self.jobs:
            raise ValueError(f"duplicate job {job.name!r}")
        self.jobs[job.name] = job
        self.push(at - self.now, "arrive", job.priority, job=job.name)

    def ready(self, name):
        return all(self.jobs[d].done() for d in self.jobs[name].deps if d in self.jobs)

    def assign(self):
        self.waiting.sort(key=lambda n: (self.jobs[n].priority, -self.jobs[n].duration, n))
        for name in list(self.waiting):
            if not self.idle:
                break
            if not self.ready(name):
                continue
            worker = self.idle.popleft()
            job = self.jobs[name]
            job.started = self.now
            self.waiting.remove(name)
            self.busy_time[worker] += job.duration
            self.push(job.duration, "finish", job=name, worker=worker)

    def events(self):
        while self.queue:
            event = heapq.heappop(self.queue)
            self.now = event.time
            handler = getattr(self, f"on_{event.kind}")
            handler(**event.payload)
            self.assign()
            yield event

    def on_arrive(self, job):
        self.waiting.append(job)
        self.trace.append((self.now, "arrive", job))

    def on_finish(self, job, worker):
        self.jobs[job].finished = self.now
        self.idle.append(worker)
        self.trace.append((self.now, "finish", job, worker))


def build_jobs(n, seed):
    rnd = randoms(seed)
    jobs = []
    for i in range(n):
        duration = 1 + int(next(rnd) * 9)
        priority = int(next(rnd) * 3) + 1
        deps = []
        if i > 2 and next(rnd) < 0.4:
            deps = sorted({f"J{int(next(rnd) * i):02}" for _ in range(2)})
        jobs.append((Job(f"J{i:02}", duration, priority, deps), int(next(rnd) * 30)))
    return jobs


def main():
    sched = Scheduler(workers=3)
    for job, at in build_jobs(30, seed=99):
        sched.submit(job, at)
    try:
        sched.submit(Job("J00", 1), 0)
    except ValueError as exc:
        print("rejected:", exc)

    for index, event in enumerate(sched.events()):
        if index < 8 or index % 10 == 0:
            print(f"t={event.time:6.1f} p={event.priority} {event.kind:<6} {event.payload}")
    print("makespan", sched.now)

    jobs = sorted(sched.jobs.values(), key=lambda j: (j.started, j.name))
    for chunk in chunked(jobs, 6):
        print(" ".join(f"{j.name}@{j.started:g}-{j.finished:g}" for j in chunk))
    print(jobs[0])
    print(asdict(jobs[1]))
    print(replace(jobs[2], name="copy", duration=100))
    print(Event(1.0, 0, 1) < Event(1.0, 0, 2), Event(1.0, 0, 1))

    for worker, busy in sorted(sched.busy_time.items()):
        print(f"{worker}: {busy:3d} {busy / sched.now:6.1%}")

    arrived = {e[2]: e[0] for e in sched.trace if e[1] == "arrive"}
    lateness = {j.name: j.started - arrived[j.name] for j in jobs}
    worst = sorted(lateness.items(), key=lambda kv: kv[1], reverse=True)[:3]
    best = sorted(lateness.items(), key=lambda kv: (kv[1], kv[0]))[:3]
    print(pairs(worst))
    print(pairs(best))

    by_priority = itertools.groupby(sorted(jobs, key=lambda j: j.priority), key=lambda j: j.priority)
    for priority, group in by_priority:
        names = [j.name for j in group]
        print(priority, len(names), names[:5])

    finish_times = [e[0] for e in sched.trace if e[1] == "finish"]
    gaps = [b - a for a, b in pairwise(finish_times)]
    print(take(10, gaps), max(gaps), sum(gaps))
    print(list(unique(j.priority for j in jobs)))
    print("".join(roundrobin("ABC", "D", "EF")))
    print(take(5, itertools.cycle("xy")), take(4, itertools.count(10, 5)))
    print(list(itertools.accumulate([3, 1, 4, 1, 5])))
    print(pairs(list(itertools.combinations("ABCD", 2))[:4]), len(list(itertools.permutations(range(4)))))
    print(pairs(list(itertools.product([0, 1], repeat=3))[-3:]))
    print(list(itertools.chain.from_iterable([[1], [2, 3], []])))
    print(pairs(list(itertools.zip_longest([1, 2, 3], "a", fillvalue="-"))))

    avg = RunningAverage()
    for v in (10, 20, 60):
        print("avg", avg.send(v))
    print("count", avg.count)
    other = RunningAverage()
    other.send(1)
    other.send(2)
    print("end", [other.count])

    heap = []
    for i, word in enumerate("the quick brown fox jumps over the lazy dog".split()):
        heapq.heappush(heap, (len(word), word, i))
    print([heapq.heappop(heap)[1] for _ in range(len(heap))])
    origin = Point()
    path = list(itertools.accumulate([Point(1, 0), Point(0, 2), Point(-1, 1)], initial=origin))
    print(path[-1], len(set(path)), {origin: "start"}[Point(0, 0)])
    print("frozen:", "FrozenInstanceError")


main()
