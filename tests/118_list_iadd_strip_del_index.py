# `xs += ys` extends the list itself (every alias sees it), strip/lstrip/rstrip use
# their argument, `del d[k]` of a missing key is a KeyError and list.index of a
# missing value a ValueError.

def add(xs):
    xs += [9]

x = [1]
add(x)
print(x)

g = [1, 2]
h = g
g += [3]
g += g
print(g, h, g is h)
g += "ab"
print(h)
g += []
print(len(h))

def local():
    a = [0]
    b = a
    a += [1, 2]
    for i in range(3):
        a += [i]
    c = a + [7]
    a = a + [8]
    a += [9]
    return [a, b, c]

print(local())

def upvalue():
    items = []
    seen = items
    def push(v):
        nonlocal items
        items += [v]
    push(1)
    push(2)
    return [items, seen]

print(upvalue())

kept = [1]
other = kept
def push_global():
    global kept
    kept += [2]
push_global()
print(kept, other)

class Box:
    def __init__(self):
        self.items = []
        self.count = 0
    def push(self, v):
        alias = self.items
        self.items += [v]
        self.count += 1
        return alias

box = Box()
first = box.items
print(box.push(1), box.push(2), first, box.count)
outside = box.items
box.items += [3]
print(outside, box.items is outside)

def untyped(o):
    seen = o.items
    o.items += [4]
    return seen

print(untyped(box))

d = {"k": [1], "n": 1, "s": "a"}
inner = d["k"]
d["k"] += [1]
d["n"] += 2
d["n"] += 1
d["s"] += "b"
print(d, inner)
grid = [[0], [1]]
row = grid[1]
grid[1] += [2]
print(grid, row)

# other types keep `+`
n = 1
n += 2
n += 1.5
s = "a"
t = s
s += "b"
print(n, s, t)
acc = {1}
try:
    xs = [1]
    xs += 5
except TypeError:
    print("TypeError")
try:
    xs = [1]
    xs += None
except TypeError:
    print("TypeError")
try:
    xs = [1]
    y = 2
    xs += y
except TypeError:
    print("TypeError")

class Joined:
    def __init__(self):
        self.n = 0
    def __add__(self, o):
        self.n += 1
        return self

j = Joined()
k = j
j += [1]
print(j is k, k.n)

def churn():
    out = []
    for i in range(20000):
        out += [str(i)]
    return len(out), out[-1]

count, last = churn()
print(count, last)

# strip, lstrip, rstrip with and without characters
for text in ["xxaxx", "--a--", "abcba", "  a  ", "", "xyxy", "a.b.", "[v]"]:
    for chars in ["x", "-", "ab", "xy", " ", "", ".][", None]:
        print(repr(text.strip(chars)), repr(text.lstrip(chars)), repr(text.rstrip(chars)))
    print(repr(text.strip()), repr(text.lstrip()), repr(text.rstrip()))
print("xxaxx".strip("x"), "--a".strip("-"), "0012300".lstrip("0"), "1.5000".rstrip("0"))
spaced = "\t a \n"
print(len(spaced.strip()), len(spaced.lstrip()), len(spaced.rstrip()), len(spaced.strip(None)), len(spaced.rstrip("\n")))
for method in range(3):
    try:
        if method == 0:
            "a".strip(1)
        elif method == 1:
            "a".lstrip([1])
        else:
            "a".rstrip(2.5)
    except TypeError:
        print("TypeError")

# del of a missing key
def drop(table, key):
    try:
        del table[key]
    except KeyError as e:
        return "KeyError " + str(e)
    return "dropped"

table = {"a": 1, 2: 3}
print(drop(table, "no"))
print(drop(table, 7))
print(drop(table, "a"), drop(table, "a"), drop(table, 2), table)
print(drop({(1, 2): 0}, "k k"))
try:
    del table["gone"]
except LookupError:
    print("LookupError")

# list.index of a missing value
def where(xs, v):
    try:
        return xs.index(v)
    except ValueError as e:
        return "ValueError " + str(e)

names = ["a", "b", "c"]
print(where(names, "b"), where(names, "zz"), where([], 1), where([1, 2], 9), where([1.5], None))
print(where(names, "c"), names.index("a"))
print("ok")
