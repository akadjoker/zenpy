# Core pieces of the game: deterministic random numbers, a small ECS, events, a binary heap.
# No input, no output, no clock: the same module runs headless and under a window backend.


class Rng:
    """31-bit LCG: the same numbers in CPython and zen (no big ints)."""

    def __init__(self, seed):
        self.state = seed % 2147483648

    def next(self):
        self.state = (self.state * 1103515245 + 12345) % 2147483648
        return self.state >> 4

    def below(self, n):
        return self.next() % n

    def chance(self, percent):
        return self.below(100) < percent

    def pick(self, items):
        return items[self.below(len(items))]

    def unit(self):
        return (self.next() % 10000) / 10000.0

    def shuffle(self, items):
        i = len(items) - 1
        while i > 0:
            j = self.below(i + 1)
            items[i], items[j] = items[j], items[i]
            i -= 1


class Heap:
    """Min-heap of [priority, order, value]; order keeps ties first-in first-out."""

    def __init__(self):
        self.data = []
        self.count = 0

    def __len__(self):
        return len(self.data)

    def push(self, priority, value):
        self.count += 1
        item = [priority, self.count, value]
        data = self.data
        data.append(item)
        i = len(data) - 1
        while i > 0:
            parent = (i - 1) // 2
            if self.less(data[i], data[parent]):
                data[i], data[parent] = data[parent], data[i]
                i = parent
            else:
                break

    def less(self, a, b):
        if a[0] != b[0]:
            return a[0] < b[0]
        return a[1] < b[1]

    def pop(self):
        data = self.data
        top = data[0]
        last = data.pop()
        if len(data) > 0:
            data[0] = last
            i = 0
            n = len(data)
            while True:
                l = 2 * i + 1
                r = l + 1
                m = i
                if l < n and self.less(data[l], data[m]):
                    m = l
                if r < n and self.less(data[r], data[m]):
                    m = r
                if m == i:
                    break
                data[i], data[m] = data[m], data[i]
                i = m
        return top[2]


class Events:
    """A queue of named events with listeners; listeners may emit more events while the queue drains."""

    def __init__(self):
        self.queue = []
        self.listeners = {}
        self.log = []
        self.delivered = 0

    def on(self, name, fn):
        if name not in self.listeners:
            self.listeners[name] = []
        self.listeners[name].append(fn)

    def emit(self, name, data):
        self.queue.append([name, data])

    def drain(self, frame):
        guard = 0
        while len(self.queue) > 0:
            guard += 1
            if guard > 10000:
                raise RuntimeError("event storm at frame %d" % frame)
            name, data = self.queue.pop(0)
            self.log.append("%d %s %s" % (frame, name, describe(data)))
            for fn in self.listeners.get(name, []):
                fn(data)
                self.delivered += 1


def describe(data):
    if isinstance(data, dict):
        return ",".join(["%s=%s" % (k, describe(data[k])) for k in sorted(data)])
    if isinstance(data, float):
        return "%.2f" % data
    if isinstance(data, list):
        return "[" + " ".join([describe(x) for x in data]) + "]"
    return str(data)


class World:
    """Entities are ints; components live in one dict per component name."""

    def __init__(self):
        self.next_id = 1
        self.components = {}
        self.alive = {}
        self.dead = []
        self.tags = {}

    def spawn(self, tag, comps):
        eid = self.next_id
        self.next_id += 1
        self.alive[eid] = True
        self.tags[eid] = tag
        for name in comps:
            self.add(eid, name, comps[name])
        return eid

    def add(self, eid, name, value):
        if name not in self.components:
            self.components[name] = {}
        self.components[name][eid] = value

    def get(self, eid, name):
        table = self.components.get(name)
        if table is None or eid not in table:
            return None
        return table[eid]

    def has(self, eid, name):
        table = self.components.get(name)
        return table is not None and eid in table

    def remove(self, eid, name):
        table = self.components.get(name)
        if table is not None and eid in table:
            table.pop(eid)

    def kill(self, eid):
        if eid in self.alive:
            self.dead.append(eid)

    def flush(self):
        gone = []
        for eid in self.dead:
            if eid not in self.alive:
                continue
            self.alive.pop(eid)
            self.tags.pop(eid)
            for name in self.components:
                table = self.components[name]
                if eid in table:
                    table.pop(eid)
            gone.append(eid)
        self.dead = []
        return gone

    def query(self, *names):
        """Ids that have every component, in id order."""
        if len(names) == 0:
            return sorted(self.alive)
        tables = []
        for n in names:
            t = self.components.get(n)
            if t is None:
                return []
            tables.append(t)
        tables.sort(key=len)
        out = [eid for eid in tables[0] if all(eid in t for t in tables[1:])]
        out.sort()
        return out

    def count(self, tag):
        return len([e for e in self.tags if self.tags[e] == tag])

    def to_data(self):
        comps = {}
        for name in sorted(self.components):
            table = self.components[name]
            if len(table) > 0:
                comps[name] = [[eid, table[eid]] for eid in sorted(table)]
        return {"next_id": self.next_id, "tags": [[e, self.tags[e]] for e in sorted(self.tags)], "components": comps}

    def load_data(self, data):
        self.next_id = data["next_id"]
        self.alive = {}
        self.tags = {}
        self.components = {}
        self.dead = []
        for pair in data["tags"]:
            self.alive[pair[0]] = True
            self.tags[pair[0]] = pair[1]
        for name in data["components"]:
            for pair in data["components"][name]:
                self.add(pair[0], name, pair[1])
