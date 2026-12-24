# GC stress through a real workload: entity system with trees, linked lists, cycles,
# generators holding references, dict/set churn and string building.
class Node:
    def __init__(self, val):
        self.val = val
        self.children = []
        self.parent = None
    def add(self, c):
        c.parent = self
        self.children.append(c)
        return c

def build(depth, width, base):
    root = Node(base)
    if depth > 0:
        for i in range(width):
            root.add(build(depth - 1, width, base * width + i))
    return root

def tree_sum(n):
    s = n.val
    for c in n.children:
        s += tree_sum(c)
    return s

def walk(n):
    yield n.val
    for c in n.children:
        for v in walk(c):
            yield v

class Link:
    def __init__(self, v, nxt):
        self.v = v
        self.next = nxt

def make_list(n):
    head = None
    for i in range(n):
        head = Link(i, head)
    return head

def list_len(h):
    n = 0
    while h is not None:
        n += 1
        h = h.next
    return n

class Entity:
    def __init__(self, id):
        self.id = id
        self.comp = {"pos": [id, id * 2], "tags": set(["e" + str(id % 7)])}
        self.friends = []
        self.name = "entity_" + str(id) + "_" + "x" * (id % 13)

world = {}
checks = []
for gen in range(30):
    for i in range(400):
        eid = gen * 400 + i
        e = Entity(eid)
        world[eid] = e
        if eid > 0 and (eid - 1) in world:
            prev = world[eid - 1]
            e.friends.append(prev)
            prev.friends.append(e)
    dead = [k for k in world if (k * 2654435761) % 7 < 4]
    for k in dead:
        del world[k]
    t = build(4, 4, gen)
    w = walk(t)
    partial = [next(w) for _ in range(20)]
    lst = make_list(2000)
    s = ""
    for k in sorted(world)[:50]:
        s += world[k].name[:8]
    tags = set()
    for e in world.values():
        for tg in e.comp["tags"]:
            tags.add(tg)
    checks.append((len(world), tree_sum(t), sum(partial), list_len(lst), len(s), len(tags)))

for c in checks[::6]:
    print(c)
alive_friends = 0
for e in world.values():
    for f in e.friends:
        alive_friends += f.id % 3
print(len(world), alive_friends)

cyc = []
for i in range(5000):
    a = Node(i)
    b = a.add(Node(-i))
    b.children.append(a)
    if i % 1000 == 0:
        cyc.append(a)
print([c.children[0].children[0].val for c in cyc])

big = {}
for i in range(20000):
    big["k" + str(i)] = [i, str(i), {"n": i}]
for i in range(0, 20000, 2):
    del big["k" + str(i)]
for i in range(20000, 25000):
    big["k" + str(i)] = (i,)
acc = 0
for k, v in big.items():
    acc += v[0]
print(len(big), acc, big["k19999"][2]["n"], big["k24999"])
strs = []
for i in range(3000):
    x = str(i) * 3
    x += "-" + x[::-1]
    strs.append(x.upper() if i % 2 else x)
print(len("".join(strs)), strs[1234], strs[-1])
