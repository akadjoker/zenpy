# J56: a name the class body already defined wins over a local or a global of that name, and a class passed to a
# native is callable. Runs the same under python3.
SIZE = 100
NAME = "global"
SCALE = 7

def twice(n):
    return -1

class Board:
    SIZE = 8
    CELLS = SIZE * SIZE
    NAME = "b" + str(SIZE)
    LABEL = f"{NAME}:{SIZE}"
    ROW = [0] * SIZE
    PAIR = (SIZE, CELLS)
    TABLE = {"size": SIZE, NAME: SCALE}
    NEG = -SIZE
    NEXT = SIZE + 1 if CELLS > 60 else SIZE
    SIZE = SIZE + 1
    AFTER = SIZE

    def cells(self, k=SIZE, n=CELLS, *more):
        return (k, n, SIZE)

    def named(self, name=NAME, scale=SCALE, half=SIZE / 2):
        return (name, scale, half)

b = Board()
assert b.CELLS == 64 and b.SIZE == 9 and b.AFTER == 9 and b.NEG == -8 and b.NEXT == 9
assert b.NAME == "b8" and b.LABEL == "b8:8" and len(b.ROW) == 8
assert b.PAIR[0] == 8 and b.PAIR[1] == 64
assert b.TABLE == {"size": 8, "b8": 7}
r = b.cells()
assert r[0] == 9 and r[1] == 64 and r[2] == 100      # the body of a method reads the global
r = b.named()
assert r[0] == "b8" and r[1] == 7 and r[2] == 4.5
assert SIZE == 100 and NAME == "global"

# comprehensions and lambdas do not see the names of the class; the first iterable does
class Comp:
    SIZE = 3
    ALL = [SIZE for i in range(SIZE)]
    NESTED = [(i, j) for i in range(SIZE) for j in range(2) if SIZE > 50]
    SHADOW = [SIZE for SIZE in range(2)]
    DICT = {i: SIZE for i in range(SIZE)}
    TOTAL = sum(SIZE for i in range(SIZE))
    CALL = (lambda: SIZE)()
    CALL_D = (lambda n=SIZE: n)()
    AFTER = SIZE
assert Comp.ALL == [100, 100, 100] and len(Comp.NESTED) == 6 and Comp.SHADOW == [0, 1]
assert Comp.DICT == {0: 100, 1: 100, 2: 100} and Comp.TOTAL == 300 and Comp.CALL == 100 and Comp.CALL_D == 3
assert Comp.AFTER == 3

# a method defined above, called while the class is made
class Early:
    def twice(n):
        return n * 2
    EIGHT = twice(4)
    LIST = list(map(twice, [1, 2]))
assert Early.EIGHT == 8 and Early.LIST == [2, 4]

# a method that comes further down is not defined yet: the global is read
class Late:
    VALUE = twice(4)
    def twice(self):
        return 5
assert Late.VALUE == -1 and Late().twice() == 5

# in a function: the class wins over the local, and the local comes back after
def make(SIZE):
    KIND = "local"
    class Inner:
        TAG = KIND + "!"
        SIZE = 2
        AREA = SIZE * SIZE
        def get(self, k=SIZE, tag=TAG):
            return (k, tag)
    return (Inner, SIZE, KIND)
made = make(50)
i = made[0]()
assert i.AREA == 4 and i.TAG == "local!" and i.get()[0] == 2 and i.get()[1] == "local!"
assert made[1] == 50 and made[2] == "local"

# a subclass does not see the names of its parent
class Sub(Board):
    TWO = SIZE * 2
assert Sub().TWO == 200 and Sub().CELLS == 64

# a value with the name of a function of the module: called with what the class holds
class Fn:
    twice = [5, 6]
    FIRST = twice[0]
    twice = len(twice)
    N = twice + 1
assert Fn().FIRST == 5 and Fn().N == 3

# --- a class as the function of a native ---
class P:
    def __init__(self, a, b=2):
        self.v = a
        self.b = b
    def __lt__(self, o):
        return self.v < o.v
    def __repr__(self):
        return "P(" + str(self.v) + ")"

assert [p.v for p in map(P, [1, 2])] == [1, 2]
assert [p.b for p in map(P, [1])] == [2]
class Rest:
    def __init__(self, a, *rest):
        self.v = (a, len(rest))
assert [list(r.v) for r in map(Rest, [7])] == [[7, 0]]
assert repr(list(map(P, "ab"))) == "[P(a), P(b)]"
assert sorted([3, 1, 2], key=P) == [1, 2, 3]
assert max([3, 1, 9, 2], key=lambda n: -n) == 1
zs = [5, 4]
zs.sort(key=P)
assert zs == [4, 5]
errs = list(map(ValueError, ["m1", "m2"]))
assert [str(e) for e in errs] == ["m1", "m2"] and isinstance(errs[0], ValueError)

class Bad(ValueError):
    def __init__(self, code):
        super().__init__("code " + str(code))
        self.code = code
bads = list(map(Bad, [1, 2]))
assert str(bads[1]) == "code 2" and bads[0].code == 1

class Empty:
    pass
refused = False
try:
    list(map(Empty, [1]))
except Exception:  # a RuntimeError in zen, as Empty(1) is
    refused = True
assert refused

class Two:
    def __init__(self, a, b):
        self.a = a
try:
    list(map(Two, [1]))
    assert False
except TypeError:
    pass

class Raises:
    def __init__(self, a):
        if a == 2:
            raise KeyError(a)
        self.a = a
seen = []
try:
    for r in map(Raises, [1, 2, 3]):
        seen.append(r.a)
    assert False
except KeyError:
    pass
assert 2 not in seen and 3 not in seen

# __init__ that calls natives with classes again, and makes garbage
class Node:
    def __init__(self, depth):
        self.junk = [str(k) + "x" * 50 for k in range(20)]
        self.kids = list(map(Node, [depth - 1] * 2)) if depth > 0 else []
        self.depth = depth
    def count(self):
        n = 1
        for k in self.kids:
            n += k.count()
        return n
trees = list(map(Node, [6, 5, 0, 7]))
assert [t.count() for t in trees] == [127, 63, 1, 255]
assert all(len(t.junk) == 20 and t.junk[19][:3] == "19x" for t in trees)

class Busy:
    def __init__(self, a):
        self.a = a
        for k in range(300):
            junk = ["y" * 200 for j in range(20)]
rb = list(map(Busy, range(40)))
assert [x.a for x in rb] == list(range(40))
print("ok")
