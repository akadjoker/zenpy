# Object keys, native key functions, class decorators and chained comparisons. Every value is CPython's.
import time

fails = []


def check(name, got, want):
    if got != want:
        fails.append(name)
        print("FAIL", name, got, want)


# --- objects without __hash__ as keys: spread over the table, equal only to themselves


class Plain:
    pass


items = [Plain() for i in range(3000)]
seen = set(items)
check("set size", len(seen), 3000)
check("found", all(o in seen for o in items), True)
check("another one", Plain() in seen, False)
table = {}
for i, o in enumerate(items):
    table[o] = i
check("dict", [table[items[0]], table[items[1500]], table[items[2999]]], [0, 1500, 2999])
del table[items[7]]
check("deleted", [items[7] in table, len(table)], [False, 2999])
pairs = {(o, 1): i for i, o in enumerate(items)}
check("tuple of object", [pairs[(items[5], 1)], (items[5], 2) in pairs], [5, False])


def fn():
    return 1


check("functions and classes", {fn: "f", Plain: "c", len: "n"}[Plain], "c")
check("same hash", hash(items[0]) == hash(items[0]), True)


def fill(n):
    t = time.time()
    s = set()
    for i in range(n):
        s.add(Plain())
    return len(s), time.time() - t


n, spent = fill(20000)
check("20000 objects", n, 20000)
check("not one bucket", spent < 0.5, True)  # 3 ms when they are spread, over a second when they are not


class Cell:
    def __init__(self, x):
        self.x = x

    def __eq__(self, o):
        return isinstance(o, Cell) and self.x == o.x

    def __hash__(self):
        return hash(self.x)


check("__hash__ and __eq__", len({Cell(1), Cell(1), Cell(2)}), 2)

# --- a native as key= gives the item, not its key

check("max abs", max(-3, 2, key=abs), -3)
check("min abs", min(-1, 2, key=abs), -1)
check("max len", max(["bb", "aa", "c"], key=len), "bb")
check("min len", min(["bb", "aa"], key=len), "bb")
check("one item", max([-4], key=abs), -4)
check("sorted", sorted([-3, 2, -1], key=abs), [-1, 2, -3])
words = ["ccc", "a", "bb"]
words.sort(key=len)
check("sort", words, ["a", "bb", "ccc"])

# --- the keywords of the outer call are not the key function's

check("sorted sorted", sorted([[1, 3], [2, 1]], key=sorted, reverse=True), [[1, 3], [2, 1]])
check("sorted min", sorted([[2, 5], [1, 9]], key=min), [[1, 9], [2, 5]])
check("max max", max([[1, 9], [5, 2]], key=max), [1, 9])
check("inside a lambda", sorted([3, 1, -2], key=lambda x: max(x, 0)), [-2, 1, 3])
check("own keywords", sorted([[1, -5], [2, 3]], key=lambda v: max(v, key=abs), reverse=True), [[2, 3], [1, -5]])


def bad(x):
    raise ValueError("no key")


try:
    sorted([2, 1], key=bad, reverse=True)
except ValueError as e:
    check("raised", str(e), "no key")
check("after the raise", sorted([[3], [1]], key=max), [[1], [3]])
try:
    max([[1], []], key=max)
except ValueError:
    pass
check("after a native raise", [max([1, 5, 2]), min(4, 3)], [5, 3])


class Low:
    def __init__(self, v):
        self.v = v

    def __lt__(self, o):
        return min(self.v, 100) < min(o.v, 100)


check("__lt__", [q.v for q in sorted([Low(3), Low(1), Low(2)], reverse=True)], [3, 2, 1])

# --- decorators on a class

log = []


def register(c):
    log.append(c.__name__)
    return c


def tag(name):
    def deco(c):
        log.append(name)
        return c

    return deco


@register
class A:
    def one(self):
        return 1


def after():
    return 2


check("class decorated", [log, A().one(), after()], [["A"], 1, 2])
log.clear()


@tag("outer")
@register
@tag("inner")
class B(A):
    size = 4

    def __init__(self, x):
        def twice(v):
            return v * 2

        self.x = twice(x)


check("order", log, ["inner", "B", "outer"])
check("still the class", [B(3).x, B(3).one(), B(1).size], [6, 1, 4])


def singleton(c):
    made = []

    def get():
        if not made:
            made.append(c())
        return made[0]

    return get


@singleton
class Config:
    def __init__(self):
        self.level = 5


check("replaced", [Config() is Config(), Config().level], [True, 5])

log.clear()


def note(f):
    log.append(f.__name__)
    return f


@note
@note
def outer():
    def inner():
        return 7

    @note
    def last():
        return inner()

    return last()


check("a def inside a decorated def", [outer(), log], [7, ["outer", "outer", "last"]])


def local():
    @note
    def g():
        def h():
            return 8

        return h()

    return g()


check("local", local(), 8)

# --- is, is not, in, not in chain like the others

x = None
two = 2
a = []
check("is", [x is None is None, a is a is a, a is a is x, 1 != two is not None], [True, True, False, True])
check("in", ["a" in "abc" in ["abc"], 1 in [1] == True, "b" not in "abc" in ["abc"]], [True, False, False])
check("not in", ["z" not in "abc" in ["abc"], "a" in "abc" not in ["abc"], 1 == 1 in [True]], [True, False, True])
check("mixed", [1 < 2 == 2, 5 > 3 != 4, 1 < two is not None is not x, not 1 in [1]], [True, True, False, False])
calls = []


def f(v):
    calls.append(v)
    return v


check("middle once", [f(1) in f([1]) is not f(None), calls], [True, [1, [1], None]])
calls.clear()
check("stops early", [f(1) in f([2]) in f([]), calls], [False, [1, [2]]])
branches = []
for v in (None, 1, 5):
    if v is not None is x:
        branches.append("is")
    if v in (1, 5) not in [2]:
        branches.append(v)
    if v is None in (True, None):
        branches.append("none")
    while v is not None != 1 and 0 < v in (5, 6):
        branches.append("while")
        break
check("conditions", branches, ["none", "is", 1, "is", 5, "while"])
print("ok" if not fails else "bad")
