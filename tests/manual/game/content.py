# Items, inventory and the dialogue tree.


class ItemDef:
    def __init__(self, name, weight, stack, kind, power):
        self.name = name
        self.weight = weight
        self.stack = stack
        self.kind = kind
        self.power = power

    def __repr__(self):
        return "ItemDef(%s)" % self.name


ITEMS = {
    "key": ItemDef("key", 1, 5, "key", 0),
    "potion": ItemDef("potion", 2, 3, "heal", 4),
    "coin": ItemDef("coin", 0, 999, "money", 1),
    "sword": ItemDef("sword", 6, 1, "weapon", 2),
    "arrow": ItemDef("arrow", 1, 20, "junk", 0),
}


class InventoryFull(Exception):
    def __init__(self, name, why):
        Exception.__init__(self, "%s: %s" % (name, why))
        self.name = name
        self.why = why


class Inventory:
    def __init__(self, slots, max_weight):
        self.slots = slots
        self.max_weight = max_weight
        self.stacks = []   # [name, count]

    def weight(self):
        return sum([ITEMS[s[0]].weight * s[1] for s in self.stacks])

    def count(self, name):
        return sum([s[1] for s in self.stacks if s[0] == name])

    def add(self, name, n):
        d = ITEMS[name]
        if self.weight() + d.weight * n > self.max_weight:
            raise InventoryFull(name, "too heavy (%d + %d > %d)" % (self.weight(), d.weight * n, self.max_weight))
        left = n
        for s in self.stacks:
            if s[0] == name and s[1] < d.stack:
                room = d.stack - s[1]
                take = room if room < left else left
                s[1] += take
                left -= take
                if left == 0:
                    return n
        while left > 0:
            if len(self.stacks) >= self.slots:
                added = n - left
                if added == 0:
                    raise InventoryFull(name, "no free slot")
                return added
            take = d.stack if d.stack < left else left
            self.stacks.append([name, take])
            left -= take
        return n

    def take(self, name, n):
        if self.count(name) < n:
            return False
        left = n
        i = len(self.stacks) - 1
        while i >= 0 and left > 0:
            s = self.stacks[i]
            if s[0] == name:
                t = s[1] if s[1] < left else left
                s[1] -= t
                left -= t
                if s[1] == 0:
                    self.stacks.pop(i)
            i -= 1
        return True

    def summary(self):
        merged = {}
        for s in self.stacks:
            merged[s[0]] = merged.get(s[0], 0) + s[1]
        return " ".join(["%s:%d" % (k, merged[k]) for k in sorted(merged)]) + " w=%d/%d s=%d/%d" % (
            self.weight(), self.max_weight, len(self.stacks), self.slots)

    def to_data(self):
        return {"slots": self.slots, "max_weight": self.max_weight, "stacks": [list(s) for s in self.stacks]}

    def load_data(self, data):
        self.slots = data["slots"]
        self.max_weight = data["max_weight"]
        self.stacks = [list(s) for s in data["stacks"]]


# Dialogue: nodes with a line, and choices guarded by conditions; choosing may set flags or give items.
DIALOGUE = {
    "start": {"line": "Old Nell: Another one lost in the crypt?",
              "choices": [["Who are you?", "who", None, None],
                          ["The slimes are everywhere.", "quest", "not quest_given", None],
                          ["I killed your slimes.", "reward", "quest_done and not rewarded", None],
                          ["Bye.", None, None, None]]},
    "who": {"line": "Old Nell: I keep the keys. Or kept them, before the slimes.",
            "choices": [["Back.", "start", None, None]]},
    "quest": {"line": "Old Nell: Kill three slimes and the north gate is yours.",
              "choices": [["Deal.", None, None, "quest_given"],
                          ["Not now.", None, None, None]]},
    "reward": {"line": "Old Nell: Take this blade, and the gate opens.",
               "choices": [["Thanks.", None, None, "rewarded"]]},
}


def condition_holds(flags, cond):
    if cond is None:
        return True
    for part in cond.split(" and "):
        part = part.strip()
        want = True
        if part.startswith("not "):
            want = False
            part = part[4:]
        if flags.get(part, False) != want:
            return False
    return True


class Conversation:
    def __init__(self, flags):
        self.flags = flags
        self.node = "start"
        self.transcript = []

    def options(self):
        node = DIALOGUE[self.node]
        return [c for c in node["choices"] if condition_holds(self.flags, c[2])]

    def line(self):
        return DIALOGUE[self.node]["line"]

    def choose(self, index):
        opts = self.options()
        if index < 0 or index >= len(opts):
            raise IndexError("choice %d of %d" % (index, len(opts)))
        c = opts[index]
        self.transcript.append("> " + c[0])
        if c[3] is not None:
            self.flags[c[3]] = True
        if c[1] is None:
            self.node = None
            return False
        self.node = c[1]
        self.transcript.append(self.line())
        return True
