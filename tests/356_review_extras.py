# Points of the review in tarefas/J65_revisao.md: deque and __index__, fsum, divmod of timedelta, harmonic_mean, fnmatch.translate, json hooks, %*d, and callbacks that empty what is being read. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import math, json, fnmatch, statistics, datetime
from collections import deque


def t(n, f):
    try:
        out(n, repr(f()))
    except Exception as e:
        out(n, type(e).__name__, "" if n in ("divmod3", "an", "kw") else e)


def free_all():
    try:
        collect()                   # zenpy's own: what nothing holds is freed now
    except NameError:
        pass


def iadd():
    d=deque([1]); e=d; d += [2]; return d, d is e
t("iadd", iadd)
def iadd2():
    d=deque([1],2); d += d; return d
t("iadd2", iadd2)
def iadd3():
    d=deque([1]); d += 5
t("iadd3", iadd3)
def imul():
    d=deque([1,2]); d *= 2; return d
t("imul", imul)
class I:
    def __index__(self): return 1
t("idx", lambda: deque([1,2,3])[I()])
def si():
    d=deque([1,2,3]); d[I()]=9; del d[I()]; d.insert(I(), 7); d.rotate(I()); return d
t("si", si)
t("maxlen", lambda: deque([1,2,3], I()))
t("ix", lambda: deque([1,2,3]).index(2, I()))
for v in ([.1]*10, [1e308,1e308,-1e308], [1e16,1,1e-16], [], [float("inf"),1], [float("inf"),float("-inf")],[1e308,1e308],["a"],5,[1,2,3], [2**70, 1.5],[float("nan"),1]):
    t("fsum", lambda: math.fsum(v))
T=datetime.timedelta
t("divmod", lambda: divmod(T(hours=5), T(hours=2)))
t("divmod2", lambda: divmod(T(hours=-5), T(hours=2)))
t("mod", lambda: T(hours=-5) % T(hours=2))
t("fd", lambda: T(hours=5) // T(hours=2))
t("fdi", lambda: T(hours=5) // 2)
t("div", lambda: (T(hours=5) / T(hours=2), T(hours=5)/2, T(hours=5)/2.5))
t("divmod3", lambda: divmod(T(hours=5), 2))
t("divmod0", lambda: divmod(T(hours=5), T(0)))
t("hm", lambda: statistics.harmonic_mean([40,60]))
t("hm2", lambda: statistics.harmonic_mean([40,60],weights=[5,30]))
t("hm3", lambda: statistics.harmonic_mean([]))
t("hm4", lambda: statistics.harmonic_mean([1,0,2]))
t("hm5", lambda: statistics.harmonic_mean([1,-1]))
t("hm6", lambda: statistics.harmonic_mean([10]))
for p in ("*.txt","a?[!b]c","[x","**a**","[]x]","[^a]","a.b","[a-c]","[c-a]","[a--b]","", "x[!]y", "[a\\]"):
    t("tr", lambda: fnmatch.translate(p))
t("oh", lambda: json.loads('{"a":{"b":1}}', object_hook=lambda d: list(d.items())))
t("oph", lambda: json.loads('{"a":{"b":1}}', object_pairs_hook=lambda d: d))
t("pf", lambda: json.loads('[1.5, 2, 1e3, NaN, -Infinity]', parse_float=str, parse_int=lambda s: s+"i", parse_constant=lambda s: s+"c"))
t("an", lambda: json.dumps([float("nan")], allow_nan=False))
t("an2", lambda: json.dumps([float("nan"),float("inf")]))
t("sk", lambda: json.dumps({(1,2):3,"a":1}, skipkeys=True))
t("sk2", lambda: json.dumps({(1,2):3,"a":1}))
class O: pass
def dflt():
    d={"a":O(),"b":2,"c":O()}
    def f(o):
        d.clear(); free_all(); return ["x" * 40, 1]
    return json.dumps(d, default=f)
t("dflt", dflt)
def dfl2():
    d=[O(),2,3,O()]
    def f(o):
        d.clear(); free_all(); return ["x" * 40, 1]
    return json.dumps(d, default=f)
t("dfl2", dfl2)

t("star", lambda: "%*d|%-*d|%.*f|%*s|%0*d" % (5, 3, 4, 7, 2, 1.23456, -6, "ab", 4, 7))
t("star2", lambda: "%*d" % (5,))
t("star3", lambda: "%*d" % ("a", 5))
t("star4", lambda: "%*.*f|%.*s|%*d" % (8, 2, 3.14159, 2, "abcdef", 0, 9))
t("fsum", lambda: math.fsum([1e308] * 300))


def nested():
    d = [["q" * 30, O(), "w" * 30], {"k": O(), "z": ["e" * 30]}, "r" * 30]

    def f(o):
        if d:
            d[0].clear()
        d.clear()
        free_all()
        return {"v": ["n" * 30, O2()]}

    class O2:
        pass

    def g(o):
        return f(o) if isinstance(o, O) else "end"
    return json.dumps(d, default=g)


t("nested", nested)
t("strkeys", lambda: json.dumps([{"b": O(), "a": 1}], default=lambda o: "o", sort_keys=True, indent=1, separators=(";", "=")))


def pairs(p):
    free_all()
    return p


t("hooks", lambda: json.loads('[{"a": {}, "b": [1, 2.5, {"c": "d"}]}, 3]', object_pairs_hook=pairs, parse_int=lambda s: s * 2))
t("both", lambda: json.loads('{"a": 1}', object_hook=lambda d: 1, object_pairs_hook=lambda p: 2))
t("big", lambda: json.loads("[123456789012345678901234567890, -1.5e3]", parse_int=str, parse_float=lambda s: s))
t("raise", lambda: json.loads('[{"a": 1}]', object_hook=lambda d: d["zz"]))
t("none", lambda: json.loads("[1, 2.5]", parse_int=None, parse_float=None, object_hook=None))


class File:
    def read(self):
        free_all()
        return '{"x": 1.50}'


t("load", lambda: json.load(File(), parse_float=str, object_hook=lambda d: [d["x"]]))
t("kw", lambda: json.loads("[]", nothing=1))
t("pos", lambda: json.loads("[]", None))


class Emptying:
    def __init__(self, d):
        self.d = d

    def __index__(self):
        self.d.clear()
        free_all()
        return 1


def emptied(use):
    d = deque(["a" * 30, "b" * 30, "c" * 30])
    return use(d, Emptying(d)), d


t("e1", lambda: emptied(lambda d, i: d[i]))
t("e2", lambda: emptied(lambda d, i: d.insert(i, 5)))
t("e3", lambda: emptied(lambda d, i: d.rotate(i)))
t("e4", lambda: emptied(lambda d, i: d.index("b" * 30, i)))
t("bad", lambda: deque([1])["a"])

EXPECTED = r"""
iadd (deque([1, 2]), True)
iadd2 deque([1, 1], maxlen=2)
iadd3 TypeError 'int' object is not iterable
imul deque([1, 2, 1, 2])
idx 2
si deque([3, 1, 7])
maxlen TypeError an integer is required
ix 1
fsum 1.0
fsum OverflowError intermediate overflow in fsum
fsum 1.0000000000000002e+16
fsum 0.0
fsum inf
fsum ValueError -inf + inf in fsum
fsum OverflowError intermediate overflow in fsum
fsum TypeError must be real number, not str
fsum TypeError 'int' object is not iterable
fsum 6.0
fsum 1.1805916207174113e+21
fsum nan
divmod (2, datetime.timedelta(seconds=3600))
divmod2 (-3, datetime.timedelta(seconds=3600))
mod datetime.timedelta(seconds=3600)
fd 2
fdi datetime.timedelta(seconds=9000)
div (2.5, datetime.timedelta(seconds=9000), datetime.timedelta(seconds=7200))
divmod3 TypeError 
divmod0 ZeroDivisionError integer division or modulo by zero
hm 48.0
hm2 56.0
hm3 StatisticsError harmonic_mean requires at least one data point
hm4 0
hm5 StatisticsError harmonic mean does not support negative values
hm6 10
tr '(?s:.*\\.txt)\\Z'
tr '(?s:a.[^b]c)\\Z'
tr '(?s:\\[x)\\Z'
tr '(?s:(?>.*?a).*)\\Z'
tr '(?s:[]x])\\Z'
tr '(?s:[\\^a])\\Z'
tr '(?s:a\\.b)\\Z'
tr '(?s:[a-c])\\Z'
tr '(?s:(?!))\\Z'
tr '(?s:[b])\\Z'
tr '(?s:)\\Z'
tr '(?s:x\\[!\\]y)\\Z'
tr '(?s:[a\\\\])\\Z'
oh [('a', [('b', 1)])]
oph [('a', [('b', 1)])]
pf ['1.5', '2i', '1e3', 'NaNc', '-Infinityc']
an ValueError 
an2 '[NaN, Infinity]'
sk '{"a": 1}'
sk2 TypeError keys must be str, int, float, bool or None, not tuple
dflt '{"a": ["xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", 1]}'
dfl2 '[["xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", 1]]'
star '    3|7   |1.23|ab    |0007'
star2 TypeError not enough arguments for format string
star3 TypeError * wants int
star4 '    3.14|ab|9'
fsum OverflowError intermediate overflow in fsum
nested '[["qqqqqqqqqqqqqqqqqqqqqqqqqqqqqq", {"v": ["nnnnnnnnnnnnnnnnnnnnnnnnnnnnnn", "end"]}]]'
strkeys '[\n {\n  "a"=1;\n  "b"="o"\n }\n]'
hooks [[('a', []), ('b', ['11', 2.5, [('c', 'd')]])], '33']
both 2
big ['123456789012345678901234567890', '-1.5e3']
raise KeyError 'zz'
none [1, 2.5]
load ['1.50']
kw TypeError 
pos TypeError loads() takes 1 positional argument but 2 were given
e1 IndexError deque index out of range
e2 (None, deque([5]))
e3 (None, deque([]))
e4 ValueError 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' is not in deque
bad TypeError sequence index must be integer, not 'str'
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
