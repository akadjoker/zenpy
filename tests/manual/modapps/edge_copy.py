import copy

flat = [1, 2.5, "x", None, True]
c = copy.deepcopy(flat)
c[0] = 9
print(flat, c)

shared = [1, 2]
data = {"a": shared, "b": shared, "c": [shared, [shared]], "d": {"e": shared}}
d = copy.deepcopy(data)
d["a"].append(3)
print(d["a"] is d["b"], d["c"][1][0] is d["a"], d["d"]["e"], shared, data["b"] is shared)

grid = [[0, 0] for i in range(5)]
g = copy.deepcopy(grid)
g[0][0] = 1
print(g, grid, g[0] is g[1])

loop = [1]
loop.append(loop)
m = {"self": None, "list": loop}
m["self"] = m
n = copy.deepcopy(m)
print(n["self"] is n, n["list"][1] is n["list"], n["list"] is loop, len(loop), loop[1] is loop)

s = set([1, 2])
both = [s, s]
t = copy.deepcopy(both)
t[0].add(3)
print(sorted(t[1]), sorted(s), t[0] is t[1])

sh = copy.copy(data)
print(sh["a"] is data["a"], sh is data, copy.copy(flat) == flat, copy.copy("s"), copy.copy(5))
print(copy.deepcopy(len) is len, copy.deepcopy(range(3)), copy.deepcopy([[], [[]], {}]))


class Bag:
    pass


bag = Bag()
bag.items = [shared, shared]
bag.name = "bag"
bag.me = bag
pack = copy.deepcopy([bag, bag, shared])
print(pack[0] is pack[1], pack[0].me is pack[0], pack[0].items[0] is pack[2], pack[0].name, pack[0] is bag)
b2 = copy.copy(bag)
print(b2.items is bag.items, b2 is bag, b2.name)


class Task:
    def __init__(self, name, tags, owner=None):
        self.name = name
        self.tags = tags
        self.owner = owner

    def __deepcopy__(self, memo):
        # the source lists are as they were while this runs
        print("hook", self.name, len(self.tags), self.tags[-1])
        return Task(self.name, copy.deepcopy(self.tags, memo), copy.deepcopy(self.owner, memo))

    def __copy__(self):
        return Task(self.name, self.tags, self.owner)


tags = ["a", ["b"]]
t1 = Task("one", tags)
t2 = Task("two", tags, t1)
out = copy.deepcopy([tags, t1, t2, t1, tags])
print(out[0] is out[1].tags, out[1].tags is out[2].tags, out[2].owner is out[1], out[3] is out[1], out[4] is out[0])
print(out[0], tags, out[0] is tags, out[0][1] is tags[1])
print(copy.copy(t1).tags is tags)


class Bad:
    def __deepcopy__(self, memo):
        raise ValueError("cannot")


keep = [[1], [2]]
try:
    copy.deepcopy([keep, keep[0], Bad()])
except ValueError as e:
    print(e, keep)


def gen():
    yield 1


try:
    copy.deepcopy([keep, gen()])
except TypeError:
    print("TypeError", keep)

deep = []
for i in range(200):
    deep = [deep]
x = copy.deepcopy(deep)
depth = 0
while x:
    x = x[0]
    depth += 1
print(depth)
