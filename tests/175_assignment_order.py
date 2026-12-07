# `target = value` runs the value first, then the target's container and index, as Python does.
log = []

def note(tag, v):
    log.append(tag)
    return v

v = [0, 0, 0]
v[note("index", 1)] = note("value", 5)
assert log == ["value", "index"] and v == [0, 5, 0]

# the value moves what the index reads
items = [1, 2, 3, 4]
items[len(items) - 1] = items.pop()
assert items == [1, 2, 4]

class Queue:
    def __init__(self):
        self.slots = [None, None, None]
        self.head = 0
        self.current = None

    def advance(self, name):
        self.head += 1
        return name

    def put(self, name):
        self.slots[self.head] = self.advance(name)

    def pick(self):
        self.current = Node("first")
        self.current.tag = self.switch()
        return self.current

    def switch(self):
        self.current = Node("second")
        return "T"

    def deep(self):
        grid = {"rows": [[0, 0], [0, 0]]}
        grid["rows"][note("y", 1)][note("x", 0)] = note("value", 9)
        return grid

class Node:
    def __init__(self, name):
        self.name = name
        self.tag = None
        self.link = None

q = Queue()
q.put("a")
assert q.slots == [None, "a", None]

# the value rebinds the attribute the target goes through
n = q.pick()
assert n.name == "second" and n.tag == "T"

log.clear()
assert q.deep() == {"rows": [[0, 0], [9, 0]]}
assert log == ["value", "y", "x"]

def container(tag, c):
    log.append(tag)
    return c

d = {}
log.clear()
container("target", d)[note("key", "k")] = note("value", 3)
assert log == ["value", "target", "key"] and d == {"k": 3}

o = Node("o")
log.clear()
container("object", o).link = note("value", 4)
assert log == ["value", "object"] and o.link == 4

# globals the value rebinds; augmented assignment reads the target first
table = [0]
def rebind():
    global table
    table = [0, 0]
    return 7

table[0] = rebind()
assert table == [7, 0]

log.clear()
v[note("index", 0)] += note("value", 2)
assert log == ["index", "value"] and v[0] == 2

class Box:
    def __init__(self):
        self.parts = [Node("a"), Node("b")]

    def run(self):
        i = 1
        self.parts[i].link = Node("c")
        self.parts[i].link.tag = self.parts[0].name + str(len(self.parts))
        return self.parts[1].link.tag

assert Box().run() == "a2"
print("ok")
