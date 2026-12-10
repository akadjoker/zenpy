# Numeric for-loops the JIT compiles (J40) must give what the interpreter gives: run with ZEN_JIT_THRESHOLD=1
# in a ZEN_JIT build. Type checks failing mid-loop, breaks, nested loops, wraparound, every compare-and-jump.
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

def plain(n):
    s = 0
    for i in range(n):
        s = s + i * 3
        if s > 1000000:
            s = s - 1000000
    return s
check(plain(3000), 495500)

def lcg(n):
    x = 12345
    t = 0
    for i in range(n):
        x = (x * 1103515245 + 12345) % 2147483648
        t += x & 1023
    return t
check(lcg(2000), 1023480)

def mods(n):
    t = 0
    for i in range(-n, n):
        t = t + i % 7 + i % 8 + i % -3 + i % -4 + i % 1 + i % -1
    return t
check(mods(50), sum([i % 7 + i % 8 + i % -3 + i % -4 for i in range(-50, 50)]))

def float_halfway(n):
    s = 0
    for i in range(n):
        if i == 500:
            s = s + 0.5
        s = s + i
    return s
check(float_halfway(1000), 499500.5)

def str_halfway(n):
    s = 0
    for i in range(n):
        if i == 7:
            s = str(s)
            return s
        s = s + i
    return s
check(str_halfway(100), "21")

def breaks(n):
    s = 0
    for i in range(n):
        s += i
        if s > 100:
            break
    return s, i
check(breaks(1000), (105, 14))

def nested(n):
    t = 0
    for i in range(n):
        for j in range(n):
            t = t + i * j
    return t
check(nested(60), sum([i * j for i in range(60) for j in range(60)]))

def rebind(n):
    t = 0
    for i in range(n):
        i = i * 2
        t += i
    return t, i
check(rebind(100), (9900, 198))

def inner_while(n):
    t = 0
    for i in range(n):
        k = i
        while k > 0:
            k = k - 3
            t = t + 1
    return t
check(inner_while(200), sum([(i + 2) // 3 for i in range(200)]))

def wrap(n):
    x = 9223372036854775000
    for i in range(n):
        x = x + 100
    return x
check(wrap(20) < 0, True)  # zen ints wrap at 64 bits

def compares(n):
    a = b = c = d = e = f = g = h = q = r = 0
    lim = n // 2
    for i in range(n):
        if i < lim: a += 1
        if i <= lim: b += 1
        if i == lim: c += 1
        if i != lim: d += 1
        if i < 10: e += 1
        if i <= 10: f += 1
        if i > 10: g += 1
        if i >= 10: h += 1
        if i == 3: q += 1
        if i != 3: r += 1
    return [a, b, c, d, e, f, g, h, q, r]
check(compares(100), [50, 51, 1, 99, 10, 11, 89, 90, 1, 99])

def kcompares(n):
    a = b = c = d = 0
    for i in range(n):
        if i < 1000000: a += 1
        if i <= 1000000: b += 1
        if i > 1000000: c += 1
        if i >= 1000000: d += 1
    return [a, b, c, d]
check(kcompares(300), [300, 300, 0, 0])

def steps():
    t = 0
    for i in range(100, 0, -7):
        t = t * 3 + i
        t = t & 65535
    for i in range(0, 100, 9):
        t = t ^ i
        t = t | 1
    return t
check(steps(), 12431)

def bools(n):
    s = 0
    for i in range(n):
        s = s + (i > 5)
    return s
check(bools(20), 14)

def big_k(n):
    s = 0
    for i in range(n):
        s = s * 6364136223846793005 + 1442695040888963407
    return s
check(big_k(3), -7280499659394350823)  # zen ints wrap at 64 bits (CPython: a bigint)

def acc(s, n):
    for i in range(n):
        s = s + i
    return s
check(acc(0, 100), 4950)
for r in range(70):  # each call leaves at the first type check; after 64 the loop is given up
    check(acc(0.5, 100), 4950.5)
check(acc(1, 100), 4951)
check(acc("", 0), "")

def turns_float(xs, n):
    s = 0
    k = 0
    for i in range(n):
        k = xs[0]
        s = s + k
    return s
check(turns_float([2], 10), 20)
check(turns_float([2.5], 10), 25.0)

def index_sum(xs, n):
    t = 0
    for i in range(n):
        t = t + xs[i % 5] + xs[-1] - xs[-5]
    return t
check(index_sum([1, 2, 3, 4, 5], 100), 700)
check(index_sum({0: 1, 1: 2, 2: 3, 3: 4, 4: 5, -1: 5, -5: 1}, 100), 700)

def index_out(xs, n):
    t = 0
    try:
        for i in range(n):
            t = t + xs[i]
    except IndexError:
        return t, "IndexError"
    return t, "none"
check(index_out([1, 2, 3], 10), (6, "IndexError"))
check(index_out([1, 2, 3], 3), (6, "none"))

def index_mixed(xs, n):
    t = 0
    for i in range(n):
        v = xs[i % 3]
        t = t + v
    return t
check(index_mixed([1, 2.5, 3], 6), 13.0)
check(index_mixed(["a", "b", "c"], 0), 0)

def consts(n):
    t = 0
    s = ""
    for i in range(n):
        s = "abc"
        t = t + 1000000007 % 11 + i % 7 + i % -3
    return t, s
check(consts(21), (21 * (1000000007 % 11) + sum([i % 7 + i % -3 for i in range(21)]), "abc"))

def bools2(n):
    lt = le = eq = 0
    for i in range(n):
        a = i < 5
        b = i <= 5
        c = i == 5
        if a: lt += 1
        if b: le += 1
        if c: eq += 1
    return lt, le, eq, a, b, c
check(bools2(10), (5, 6, 1, False, False, False))

class P:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def total(self, n):
        t = 0
        for i in range(n):
            t = t + self.x * i + self.y
        return t
check(P(2, 3).total(10), 120)
check(P(0.5, 1).total(4), 7.0)

SCALE = 3
TABLE = [5, 6, 7]
NAME = "n"
def use_globals(n):
    t = 0
    s = ""
    for i in range(n):
        t = t + SCALE * TABLE[i % 3]
        s = NAME
    return t, s
check(use_globals(6), (108, "n"))

def late_global(n):
    t = 0
    try:
        for i in range(n):
            t = t + LATER
    except NameError:
        return "NameError"
    return t
check(late_global(5), "NameError")
LATER = 2
check(late_global(5), 10)

def fsum(n):
    x = 0.0
    v = 1.5
    t = 0.0
    for i in range(n):
        x = x + v * 0.25 - i / 3
        v = v * 1.0001
        if x < -50.0:
            x = x + 100.0
        if x > 50:
            x = x - 99
        t = t + x * x
    return repr(t), repr(x), repr(v)
check(fsum(3000), fsum(3000))
check(fsum(500), ("1757772347.5647852", "-6591.07657692046", "1.5769027025651405"))

def fcmp(xs, n):
    t = 0
    for i in range(n):
        x = xs[i]
        a = x < 1.0
        b = x <= 1.0
        c = 0
        if a: c = c + 64
        if b: c = c + 128
        if x < 2.0: c = c + 1
        if x <= 2.0: c = c + 2
        if x > 0.5: c = c + 4
        if x >= 0.5: c = c + 8
        if x > 3: c = c + 16
        if x < 7: c = c + 32
        t = t * 256 + c
    return t
nan = float("nan")
inf = float("inf")
check(fcmp([0.5, 1.0, 2.0, 3.5, nan, inf, -inf, -0.0], 8), -1463900518637313053)  # wraps at 64 bits (CPython with the same wrap)

def fdiv(xs, n):
    t = 0.0
    try:
        for i in range(n):
            t = t + 1 / xs[i]
    except ZeroDivisionError:
        return "ZeroDivisionError", repr(t)
    return repr(t)
check(fdiv([1.0, 2, 4.0, 0.0], 4), ("ZeroDivisionError", "1.75"))
check(fdiv([1, 2, 4], 3), "1.75")

def fneg(n):
    x = 0.0
    y = 3
    for i in range(n):
        x = -x
        y = -y
    return repr(x), y
check(fneg(3), ("-0.0", -3))

def fmixed(n):
    t = 0
    for i in range(n):
        t = t + i * 0.5
        t = t + 1
    return repr(t)
check(fmixed(10), "32.5")

def grid(w, h):
    g = [0] * (w * h)
    for y in range(h):
        for x in range(w):
            g[y * w + x] = x * y
    t = 0
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            t = t + g[y * w + x - 1] + g[(y - 1) * w + x] - g[-1]
        for x in range(5, 3):
            t = t + 1000
        for x in range(0, w, 2):
            t = t + 1
    return t, len(g)
check(grid(20, 15), (-34853, 300))

def fill(xs, n):
    for i in range(n):
        xs[i - n] = i * 0.5
        xs[i] = xs[i] + 1
    return xs
check(fill([0, 0, 0, 0], 4), [1.0, 1.5, 2.0, 2.5])
check(fill(["a", "b"], 2), [1.0, 1.5])

def fill_str(xs, n):
    for i in range(n):
        xs[i] = "s"
    return xs
check(fill_str([1, 2, 3], 3), ["s", "s", "s"])

def fill_out(xs, n):
    try:
        for i in range(n):
            xs[i] = i
    except IndexError:
        return xs, "IndexError"
    return xs, "none"
check(fill_out([9, 9], 3), ([0, 1], "IndexError"))

def lens(xs, n):
    t = 0
    for i in range(n):
        t = t + len(xs)
    return t
check(lens([1, 2, 3], 4), 12)
check(lens("abcd", 3), 12)

class Ball:
    def __init__(self, x, vx):
        self.x = x
        self.vx = vx
class Box:
    def __init__(self, x):
        self.w = 1
        self.vx = 0.5
        self.x = x
        self.tag = None

def step(objs, n):
    t = 0.0
    for i in range(n):
        o = objs[i % len(objs)]
        t = t + o.x + o.vx
    return repr(t)
check(step([Ball(1.0, 2.0), Ball(3, 4)], 10), "50.0")
check(step([Ball(1.0, 2.0), Box(7.0)], 10), "52.5")
check(step([Box(2.0)], 6), "15.0")

def tags(objs, n):
    k = 0
    for i in range(n):
        o = objs[i]
        if o.tag == None:
            k = k + 1
    return k
check(tags([Box(1), Box(2)], 2), 2)

# Natives called from compiled code (CALLGLOBAL, CALLMOD): results, an error raised inside the loop (caught there
# or outside), a global that stops being a native, two results unpacked, a native that allocates every turn.
import math
def natives(xs, n):
    s = 0.0
    for i in range(n):
        x = xs[i % 4]
        s = s + math.sqrt(x) + min(x, 2.0) + abs(x - 3.0) + max(i % 3, 1)
    return repr(s)
check(natives([1.0, 2.0, 3.0, 4.0], 100), '561.6566092485497')

def ints(xs):
    s = 0
    for i in range(len(xs)):
        try:
            s = s + int(xs[i])
        except ValueError:
            s = s - 1000
    return s
check(ints(["4", "9", "x", "16", "y", "25"] * 5), -9730)

def ints2(xs):
    s = 0
    for i in range(len(xs)):
        s = s + int(xs[i])
    return s
def ints2_err(xs):
    try:
        return ints2(xs)
    except ValueError as e:
        return str(e)
check(ints2_err(["4"] * 20 + ["bad"]), "invalid literal for int() with base 10: 'bad'")

def low(n):
    t = 0
    for i in range(n):
        t = t + min(i, 5)
    return t
def mymin(a, b):
    return 100
_min = min
check(low(50), 235)
min = mymin
check(low(50), 5000)
min = _min
check(low(50), 235)

def dm(n):
    t = 0
    for i in range(n):
        q, r = divmod(i, 7)
        t = t + q - r
    return t
check(dm(1000), 67932)

def strs(n):
    t = 0
    for i in range(n):
        s = str(i)
        t = t + i
    return t
check(strs(200000), 19999900000)


# Script functions called from compiled code (J40 step 5): compiled whole, types that change inside the callee,
# an error raised two calls down, recursion, a check failing half way through a callee, a loop inside one, a global
# rebound to another function.
class JP:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.tag = None

def dot(a, b):
    return a.x * b.x + a.y * b.y
def run_dot(ps, n):
    t = 0
    for i in range(n):
        t = t + dot(ps[i % len(ps)], ps[(i + 1) % len(ps)])
    return t
check(run_dot([JP(1.5, 2.0), JP(0.5, 3.0)], 300), 2025.0)
check(run_dot([JP(1, 2), JP(3, 4)], 300), 3300)
check(run_dot([JP(1, 2.5), JP(3, 4)], 300), 3900.0)

def parse(s):
    return int(s) * 2
def run_parse(xs):
    t = 0
    for i in range(len(xs)):
        try:
            t = t + parse(xs[i])
        except ValueError:
            t = t - 1
    return t
def run_parse2(xs):
    t = 0
    for i in range(len(xs)):
        t = t + parse(xs[i])
    return t
check(run_parse(["1", "2", "x"] * 100), 500)
try:
    check(run_parse2(["1"] * 200 + ["q"]), "not reached")
except ValueError as e:
    check("caught " + str(e), "caught invalid literal for int() with base 10: 'q'")

def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)
def run_fib(n):
    t = 0
    for i in range(n):
        t = t + fib(i % 15)
    return t
check(run_fib(300), 19720)

def tagged(p):
    if p.tag == None:
        return p.x
    return p.tag.x + 100
def run_tag(ps, n):
    t = 0
    for i in range(n):
        t = t + tagged(ps[i % len(ps)])
    return t
q = JP(5, 6)
r = JP(1, 1)
r.tag = q
check(run_tag([JP(1, 2), JP(3, 4)], 300), 600)
check(run_tag([JP(1, 2), r, JP(3, 4)], 300), 10900)

def summ(n):
    s = 0
    for k in range(n):
        s = s + k
    return s
def run_summ(n):
    t = 0
    for i in range(n):
        t = t + summ(i % 20)
    return t
check(run_summ(500), 28500)

def inner(x):
    return abs(x) + 1
def outer(x):
    return inner(x - 5) * 2
def run_outer(n):
    t = 0
    for i in range(n):
        t = t + outer(i)
    return t
check(run_outer(400), 156460)

def f1(x):
    return x + 1
def f2(x):
    return x * 10
def run_g(n):
    t = 0
    for i in range(n):
        t = t + g(i)
    return t
g = f1
check(run_g(300), 45150)
g = f2
check(run_g(300), 448500)

def neg(x):
    return -x
def run_neg(n):
    t = 0.0
    for i in range(n):
        t = t + neg(i * 0.5)
    return t
check(run_neg(300), -22425.0)

def lvl2(s):
    return int(s)
def lvl1(s):
    return lvl2(s) + 1
def run_lvl(xs):
    t = 0
    for i in range(len(xs)):
        t = t + lvl1(xs[i])
    return t
try:
    run_lvl(["3"] * 300 + ["nope"])
except ValueError as e:
    check(str(e), "invalid literal for int() with base 10: 'nope'")


# Script methods called from compiled code (J40 step 5c): a method from the parent class, two classes with the same
# method in one loop, a field holding a function, a string argument changed inside (the caller's copy stays), a
# recursive method, an error inside one, a receiver that stops being an instance.
class m_Shape:
    def __init__(self, k):
        self.k = k
    def area(self):
        return self.k * 2
    def scaled(self, f):
        return self.area() * f
class m_Sq(m_Shape):
    def area(self):
        return self.k * self.k
class m_Circ(m_Shape):
    def area(self):
        return self.k * self.k * 3.0
class m_Plain(m_Shape):
    pass

def m_total(shapes, n):
    t = 0
    for i in range(n):
        t = t + shapes[i % len(shapes)].area()
    return t
check(m_total([m_Sq(3), m_Sq(4)], 300), 3750)
check(m_total([m_Sq(3), m_Circ(2), m_Plain(5)], 300), 3100.0)
def m_total2(shapes, n):
    t = 0
    for i in range(n):
        t = t + shapes[i % len(shapes)].scaled(2)
    return t
check(m_total2([m_Sq(3), m_Circ(2.5), m_Plain(5)], 300), 7550.0)

class m_Holder:
    def __init__(self, f):
        self.cb = f
        self.n = 1
    def bump(self, x):
        self.n = self.n + x
        return self.n
def m_twice(x):
    return x * 2
def m_callf(hs, n):
    t = 0
    for i in range(n):
        t = t + hs[i % 2].cb(i)
    return t
check(m_callf([m_Holder(m_twice), m_Holder(abs)], 300), 67200)

class m_Txt:
    def __init__(self):
        self.k = 0
    def grow(self, s):
        s += "!"
        s += "?"
        return len(s)
def m_strs(n):
    t = m_Txt()
    base = "abc"
    k = 0
    for i in range(n):
        k = k + t.grow(base)
    return [k, base]
check(m_strs(300), [1500, 'abc'])

class m_Node:
    def __init__(self, v, nxt):
        self.v = v
        self.nxt = nxt
    def depth(self):
        if self.nxt == None:
            return 1
        return 1 + self.nxt.depth()
def m_chain(n):
    head = None
    for i in range(20):
        head = m_Node(i, head)
    t = 0
    for i in range(n):
        t = t + head.depth()
    return t
check(m_chain(200), 4000)

class m_Conv:
    def __init__(self):
        self.k = 1
    def get(self, s):
        return int(s) + self.k
def m_conv(xs):
    c = m_Conv()
    t = 0
    for i in range(len(xs)):
        try:
            t = t + c.get(xs[i])
        except ValueError:
            t = t - 100
    return t
def m_conv2(xs):
    c = m_Conv()
    t = 0
    for i in range(len(xs)):
        t = t + c.get(xs[i])
    return t
check(m_conv(["1", "x", "3"] * 100), -9400)
try:
    check(m_conv2(["1"] * 200 + ["y"]), "not reached")
except ValueError as e:
    check("caught " + str(e), "caught invalid literal for int() with base 10: 'y'")

def m_bumps(n):
    h = m_Holder(None)
    t = 0
    for i in range(n):
        t = t + h.bump(i % 3)
    return t
check(m_bumps(300), 45250)

def m_nomethod(n):
    t = 0
    s = m_Sq(2)
    for i in range(n):
        if i == 250:
            s = 5
        try:
            t = t + s.area()
        except AttributeError:
            t = t + 1000
    return t
check(m_nomethod(300), 51000)


# Instances built from compiled code (J40 step 5d): __init__ compiled whole, an inherited one, none at all, one with a
# default (the interpreter's), an error inside it, a string kept in a field, many instances (collections) and instances
# kept in a list.
class k_V:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __add__(self, o):
        return k_V(self.x + o.x, self.y + o.y)
class k_W(k_V):
    def norm1(self):
        return abs(self.x) + abs(self.y)
class k_Empty:
    pass
class k_Opt:
    def __init__(self, a, b=10):
        self.s = a + b
class k_Bad:
    def __init__(self, s):
        self.v = int(s)
class k_Named:
    def __init__(self, name):
        self.name = name
        self.name += "!"

def k_make(n):
    t = 0.0
    for i in range(n):
        v = k_V(i * 0.5, 1.0)
        t = t + v.x + v.y
    return t
check(k_make(300), 22725.0)

def k_make_w(n):
    t = 0
    for i in range(n):
        w = k_W(i - 150, 2)
        t = t + w.norm1()
    return t
check(k_make_w(300), 23100)

def k_make_e(n):
    k = 0
    for i in range(n):
        e = k_Empty()
        k = k + 1
    return k
check(k_make_e(300), 300)

def k_make_opt(n):
    t = 0
    for i in range(n):
        t = t + k_Opt(i).s
    return t
check(k_make_opt(300), 47850)

def k_make_bad(xs):
    t = 0
    for i in range(len(xs)):
        try:
            t = t + k_Bad(xs[i]).v
        except ValueError:
            t = t - 7
    return t
check(k_make_bad(["1", "z", "2"] * 100), -400)

def k_make_named(n):
    base = "nm"
    t = 0
    for i in range(n):
        t = t + len(k_Named(base).name)
    return [t, base]
check(k_make_named(300), [900, 'nm'])

def k_many(n):
    t = 0.0
    acc = k_V(0.0, 0.0)
    for i in range(n):
        acc = acc + k_V(1.0, 0.5)
        t = t + acc.y
    return t
check(k_many(200000), 10000050000.0)

def k_keep(n):
    xs = []
    for i in range(n):
        xs.append(k_V(i, i + 1))
    t = 0
    for i in range(n):
        t = t + xs[i].y
    return t
check(k_keep(3000), 4501500)


# Operators on instances from compiled code (J40 step 5e): + - * / with __add__ & co, the reflected 2.0 * v, a
# constant (v * 0.5, v / 2.0), an error inside one, a check failing inside one, numbers then an instance in the same
# place.
class o_V:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __add__(self, o):
        return o_V(self.x + o.x, self.y + o.y)
    def __sub__(self, o):
        return o_V(self.x - o.x, self.y - o.y)
    def __mul__(self, s):
        return o_V(self.x * s, self.y * s)
    def __rmul__(self, s):
        return o_V(self.x * s, self.y * s)
    def __truediv__(self, s):
        return o_V(self.x / s, self.y / s)
class o_Cnt:
    def __init__(self, n):
        self.n = n
        self.extra = None
    def __add__(self, k):
        if self.extra == None:
            return o_Cnt(self.n + k)
        return o_Cnt(self.n + k + self.extra)
class o_Strict:
    def __init__(self, v):
        self.v = v
    def __add__(self, o):
        return o_Strict(self.v + int(o))

def o_ops(n):
    p = o_V(0.0, 0.0)
    q = o_V(1.0, 2.0)
    for i in range(n):
        p = p + q * 0.5
        p = p - q / 4.0
        p = 2.0 * p - p
    return [p.x, p.y]
check(o_ops(300), [75.0, 150.0])

def o_ops2(n):
    p = o_V(1, 2)
    t = 0
    for i in range(n):
        p = (p + o_V(i, 1)) * 1
        t = t + p.x - p.y
    return t
check(o_ops2(300), 4454500)

def o_cnt(xs, n):
    t = 0
    for i in range(n):
        c = xs[i % len(xs)] + i
        t = t + c.n
    return t
a = o_Cnt(1)
b = o_Cnt(2)
b.extra = 10
check(o_cnt([a, a], 300), 45150)
check(o_cnt([a, b], 300), 46800)


def o_strict(xs):
    s = o_Strict(0)
    for i in range(len(xs)):
        try:
            s = s + xs[i]
        except ValueError:
            s = s + 100
    return s.v
check(o_strict(["1", "2", "q"] * 100), 10300)

def o_mixed(n):
    t = 0.0
    for i in range(n):
        v = o_V(1.0, 1.0) * 3.0 if i % 2 == 0 else 2.0 * o_V(1.0, 2.0)
        t = t + v.x + v.y
    return t
check(o_mixed(300), 1800.0)

def o_numbers_too(n):
    t = 0
    x = 3
    for i in range(n):
        if i == 200:
            x = o_V(1, 1)
        if i < 200:
            t = t + x * 2
        else:
            t = t + (x * 2).x
    return t
check(o_numbers_too(300), 1400)


# Arithmetic whose operands change between int and float (J40 step 5f): the path the profile saw first, the
# other one after it instead of an exit; a bool leaves for the interpreter.
def n_mix(x, y):
    a = x * y + x - y
    b = a * 3 - 2 + x * 0.5
    c = (b + 1) * 2 - a
    return [a, b, c, x / 2, y / 4.0]
def n_run_mix(n):
    out = []
    for i in range(n):
        if i % 3 == 0:
            out.append(n_mix(i, i + 1))
        elif i % 3 == 1:
            out.append(n_mix(i * 0.25, 2))
        else:
            out.append(n_mix(3, i * 1.5))
    return out[-3:] + [len(out)]
check(n_run_mix(300), [[88505, 265661.5, 442820.0, 148.5, 74.5], [221.5, 699.75, 1180.0, 37.25, 0.5], [900.0, 2699.5, 4501.0, 1.5, 112.125], 300])

def n_flips(xs):
    t = 0
    for i in range(len(xs)):
        v = xs[i]
        t = t + v * 2 - 1
        t = t - v
    return t
check(n_flips([1, 2.5, 3, 4.25, True, 5] * 40), 430.0)


# Mixed int/float compares (exact up to 2^53), list append in the helper, a callee that cannot be compiled run by
# the interpreter, call results that feed operators (types kept from failed checks), LOADBOOL / NOT / IS / LOADNIL
# (J40 step 5g).
class g_P:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __mul__(self, s):
        return g_P(self.x * s, self.y * s)
    def __truediv__(self, s):
        return g_P(self.x / s, self.y / s)
    def perp(self):
        return g_P(-self.y, self.x)
    def len_sq(self):
        return self.x * self.x + self.y * self.y

def g_cmp_mix(xs):
    lt = 0
    le = 0
    eq = 0
    for i in range(len(xs)):
        v = xs[i]
        if v < 2:
            lt += 1
        if v <= 2.5:
            le += 1
        if v == 0:
            eq += 1
        w = v == 3
        z = 1.5 < v
        if w:
            eq += 10
        if z:
            lt += 100
    return [lt, le, eq]
check(g_cmp_mix([0, 0.0, 1.5, 2, 2.5, 3, 3.0, float('nan'), -1, 7.25] * 30), [15120, 180, 660])

def g_cmp_big(n):
    big = 2 ** 53 + 1
    f = 2.0 ** 53
    hits = 0
    for i in range(n):
        if big == f:
            hits += 1
        if f < big:
            hits += 10
        if f == 9007199254740992:
            hits += 100
    return hits
check(g_cmp_big(50), 5500)

def g_appends(n):
    out = []
    names = []
    for i in range(n):
        out.append(i * 2)
        names.append("s" + str(i % 3))
        if i % 7 == 0:
            out.append(i)
    return [len(out), out[-4:], names[-3:], sum(out)]
def g_appends_py(n):
    out = []
    names = []
    for i in range(n):
        out.append(i * 2)
        names.append("s" + str(i % 3))
        if i % 7 == 0:
            out.append(i)
    return [len(out), out[-4:], names[-3:], sum(out)]
check(g_appends_py(500), [572, [994, 497, 996, 998], ['s2', 's0', 's1'], 267392])

def g_inside(xs, p):
    hit = False
    for i in range(len(xs)):
        if xs[i] == p:
            hit = not hit
    return hit
class g_Box:
    def __init__(self, xs):
        self.xs = xs
    def has(self, p):
        return g_inside(self.xs, p)
    def count(self, n):
        c = 0
        for i in range(n):
            if self.has(i % 5):
                c += 1
        return c
check(g_Box([1, 2, 2, 3, 4, 4, 4]).count(400), 240)

def g_grads(pts):
    n = len(pts)
    out = []
    w = 0.0
    for k in range(n):
        g = pts[(k + 1) % n].perp() * -0.5
        out.append(g)
        w += g.len_sq()
        h = pts[k].perp() / 2.0
        w += h.x
    return [w, len(out), out[0].x, out[-1].y]
check(g_grads([g_P(i * 0.5, 3 - i) for i in range(40)]), [5668.75, 40, 1.0, -0.0])
check([g_grads([g_P(i * 0.25 + r, 1.5 - i) for i in range(30)]) for r in range(3)],
      [[2158.046875, 30, 0.25, -0.0], [2219.921875, 30, 0.25, -0.5], [2296.796875, 30, 0.25, -1.0]])

class g_Q:
    pass
def g_ident(xs, ys):
    hits = []
    a = g_Q()
    for i in range(len(xs)):
        x = xs[i]
        y = ys[i]
        r = 0
        if x is y:
            r += 1
        if not (x is not None):
            r += 2
        if not x:
            r += 4
        flag = x is a
        if flag:
            r += 8
        b = not flag
        if b and True:
            r += 16
        hits.append(r)
    return hits
q = g_Q()
row_x = [None, True, False, 0, 1, 5, q, q, None, 0]
row_y = [None, True, True, 0, 2, 5, q, g_Q(), 3, None]
check(g_ident(row_x * 20, row_y * 20)[:10], [23, 17, 20, 21, 16, 17, 17, 16, 22, 20])

def g_kmix(xs):
    t = 0
    for i in range(len(xs)):
        v = xs[i]
        if v < 2.5:
            t += 1
        if v <= -0.5:
            t += 10
        if 1.5 < v:
            t += 100
        if 4.0 >= v:
            t += 1000
    return t
check(g_kmix([0, 1, 2, 3, 4, 5, -1, 2.5, 1.5, float('nan')] * 20), 170300)

def g_imix(xs):
    t = 0
    last = None
    for i in range(len(xs)):
        v = xs[i]
        if v == 3:
            t += 1
        if v != 0:
            t += 10
        if v > 1:
            t += 100
        if v >= -1:
            t += 1000
        if v <= 2:
            t += 10000
        if last is None:
            t += 100000
        last = None
    return t
check(g_imix([0, 3, 3.0, 0.0, -0.0, 1.5, 2, 2.0, -1, -1.5, float('nan'), 7] * 20), 25813840)


# Calls from the interpreter run the compiled function (jit_enter); for x in xs (FOR_NEXT) compiled, also as a
# loop entry; a generator left to the interpreter; SHR, RSUBK, NEWARRAY, UNPACK, K compares with an int or float
# (J40 step 6a).
def h_gen(n):
    for i in range(n):
        yield i * 2

class h_P:
    def __init__(self, x, y):
        self.x = x
        self.y = y

def h_walk(xs):
    t = 0
    for x in xs:
        t += x
    return t

def h_walk_pts(ps):
    lo = 1e30
    hi = -1e30
    for p in ps:
        lo = min(lo, p.x)
        hi = max(hi, p.y)
    return [lo, hi]

def h_nested(rows):
    s = 0.0
    n = 0
    for r in rows:
        for v in r:
            s += v
            n += 1
        if n > 1000000:
            break
    return [s, n]

def h_boxes(items):
    out = []
    for it in items:
        a, b = it
        out.append(a * b - (3 - a))
    return out

def h_gen_sum(n):
    t = 0
    for v in h_gen(n):
        t += v
    return t

def h_shifts(n):
    t = 0
    for i in range(n):
        t += (i * 7919) >> (i % 5)
    return t

def h_mixk(xs):
    c = 0
    for x in xs:
        if x < 3:
            c += 1
        if x >= 2.5:
            c += 10
        y = 1.5 - x
        if y > -1:
            c += 100
    return c

def h_strs(xs):
    t = 0
    for s in xs:
        t += len(s)
    return t

check(h_walk(list(range(200))), 19900)
check(h_walk([0.5 * i for i in range(200)]), 9950.0)
check(h_walk_pts([h_P(i * 0.5, 3 - i) for i in range(100)]), [0.0, 3])
check(h_nested([[i, i + 0.5, 2] for i in range(100)]), [10150.0, 300])
check(h_boxes([(i, i + 1) for i in range(30)])[-5:], [672, 725, 780, 837, 896])
check(h_boxes([[i * 0.5, 2] for i in range(30)])[-3:], [37.5, 39.0, 40.5])
check(h_gen_sum(300), 89700)
check(h_shifts(500), 381027481)
check(h_mixk([0, 1, 2, 2.5, 3, 4.5, -2, 7] * 30), 13350)
check(h_strs(["ab", "cde", ""] * 50), 250)
check([h_walk([k, k + 1, k + 2.5]) for k in range(3)], [3.5, 6.5, 9.5])


# A function with no arguments whose loop got hot first (its JitInfo made at the back edge), then called from
# compiled code: it must not look compiled whole (fast_nargs -1); cas crashed on this.
def i_hot0():
    t = 0
    for i in range(1500):
        t += i % 7
    return t
def i_calls_hot0(n):
    s = 0
    for k in range(n):
        s += i_hot0() + k
    return s
check(i_hot0(), 4495)
check(i_calls_hot0(40), 180580)


# List building (APPEND) in place and through the helper, len() of strings, dicts and sets, string + and += in
# place only without aliases (J40 step 6b).
class j_P:
    def __init__(self, x):
        self.x = x

def j_build(n):
    sq = [i * i for i in range(n)]
    fl = [i * 0.5 for i in range(n)]
    ps = [j_P(i) for i in range(n)]
    st = ["k" + str(i) for i in range(n)]
    return [len(sq), sq[-1], fl[-1], ps[-1].x, st[-1], sum(sq)]

def j_text(n):
    s = ""
    parts = []
    for i in range(n):
        s += "ab"
        t = s + "!"
        parts.append(len(t))
    return [len(s), s[:6], parts[-3:]]

def j_text_alias(n):
    s = "x"
    keep = []
    for i in range(n):
        u = s
        s += "y"
        keep.append(u)
    return [len(s), keep[3], len(keep[-1])]

def j_lens(things):
    t = 0
    for x in things:
        t += len(x)
    return t

check(j_build(50), [50, 2401, 24.5, 49, 'k49', 40425])
check(j_text(300), [600, 'ababab', [597, 599, 601]])
check(j_text_alias(100), [101, 'xyyy', 100])
check(j_lens(["abc", [1, 2], {"a": 1, "b": 2}, {5, 6, 7}, "", "hello"] * 30), 450)


# Truth of None, lists and numbers in jumps, == / != of two bools, an instance's __neg__ (J40 step 6b).
class k_V:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def __neg__(self):
        return k_V(-self.x, -self.y)
    def __sub__(self, o):
        return k_V(self.x - o.x, self.y - o.y)
    def __mul__(self, s):
        return k_V(self.x * s, self.y * s)

class k_B:
    def __init__(self, outline):
        self.outline = outline

def k_truth(items):
    hits = []
    for it in items:
        r = 0
        if it:
            r += 1
        if not it:
            r += 2
        hits.append(r)
    return hits

def k_picks(bodies):
    solid = [b for b in bodies if b.outline]
    return len(solid)

def k_crossings(o, p):
    hit = False
    j = len(o) - 1
    for i in range(len(o)):
        a = o[i]
        b = o[j]
        if (a.y < p.y) != (b.y < p.y):
            if p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x:
                hit = not hit
        if (a.x < p.x) == (b.x < p.x):
            hit = hit
        j = i
    return hit

def k_negs(vs):
    t = 0.0
    for v in vs:
        w = -v
        d = (w - v) * 0.5
        t += d.x + d.y
    return t

check(k_truth([0, 1, -3, None, [], [0], True, False, 2.5, 0.0] * 3)[:10], [2, 1, 1, 2, 2, 1, 1, 2, 1, 2])
check(k_picks([k_B([1, 2]), k_B([]), k_B([3]), k_B(None)] * 20), 40)
ring = [k_V(0, 0), k_V(4, 0), k_V(4, 4), k_V(0, 4)]
check([k_crossings(ring, k_V(x * 0.5, 1.5)) for x in range(-2, 12)], [False, False, True, True, True, True, True, True, True, True, False, False, False, False])
check(k_negs([k_V(i, 2 * i + 1) for i in range(200)]), -59900.0)


# Fields set by name (SETFIELD), strings stored in fields marked shared, a new field left to the interpreter
# (J40 step 6b).
class l_C:
    def __init__(self):
        self.name = ""
        self.n = 0
        self.v = 0.0

def l_fill(c, n):
    s = "a"
    for i in range(n):
        c.name = s
        s += "b"
        c.n = i
        c.v = i * 0.5
    return [c.name, len(s), c.n, c.v]

def l_later(c):
    c.extra = 5
    return c.extra

class l_D:
    pass

def l_dyn(n):
    out = []
    for i in range(n):
        d = l_D()
        d.x = i
        d.y = "q" + str(i)
        d.x = d.x * 2
        out.append(d.x)
    return [sum(out), d.y]

check(l_fill(l_C(), 40), ['abbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb', 41, 39, 19.5])
check(l_fill(l_C(), 5), ['abbbb', 6, 4, 2.0])
check(l_later(l_C()), 5)
check(l_dyn(60), [3540, 'q59'])

print("ok")
