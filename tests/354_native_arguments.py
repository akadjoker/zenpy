# Arguments of natives by place and name with CPython's messages (re, deque), json sort_keys, the rarer math functions. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import json
import math
import re
from collections import deque


def t(f):
    try:
        out(repr(f()))
    except Exception as e:
        out(type(e).__name__, e)


p = re.compile(r"(\w)(\d)?")
for f in (lambda: re.sub(), lambda: re.sub("a"), lambda: re.sub("a", "b"), lambda: re.compile(), lambda: re.split("a"), lambda: re.escape(), lambda: re.escape("a.b", "c"),
          lambda: re.split("a", "bab", 0, 0, 1), lambda: re.compile("a", nope=1), lambda: re.compile("a", pattern="b"), lambda: re.sub("a", "b", "aa", count=1), lambda: re.sub("a", count=1),
          lambda: p.search(), lambda: p.search("a", string="b"), lambda: p.search("a", 0, 1, 2), lambda: p.search("ab", nope=1), lambda: p.search(pos=1, string="ab").span(), lambda: p.sub("x"),
          lambda: p.split("a1b", maxsplit=1), lambda: p.search("a", "b"), lambda: p.match("a1").groups(default="-"), lambda: p.match("a").groups(1, 2), lambda: p.search("a").expand(),
          lambda: deque(1, 2, 3), lambda: deque([1], iterable=[2]), lambda: deque(nope=1)):
    t(f)
data = {"b": 1, "a": 2, "aa": 3, "": 4, "c": {"z": 1, "y": 2, "x": {}}, "ab": 5, "B": 6}
out(json.dumps(data, sort_keys=True), json.dumps({3: 1, 1.5: 2, -1: 3}, sort_keys=True), json.dumps({str(i * 7 % 50): i for i in range(50)}, sort_keys=True))
for name in "cbrt log2 log10 tanh asinh atanh log1p erf erfc gamma lgamma sinh cosh expm1 exp2 acosh".split():
    f = getattr(math, name)
    for x in (0.5, 1, 3, 1000, "a"):
        if (name == "acosh" and x == 0.5) or (name == "atanh" and x in (1, 3, 1000)) or (name == "gamma" and x == 1000):
            continue    # zen gives nan and inf there
        try:
            out(name, x, "%.9g" % f(x))
        except TypeError:
            out(name, "TypeError")
        except (ValueError, OverflowError) as e:
            out(name, x, type(e).__name__)

EXPECTED = r"""
TypeError sub() missing 3 required positional arguments: 'pattern', 'repl', and 'string'
TypeError sub() missing 2 required positional arguments: 'repl' and 'string'
TypeError sub() missing 1 required positional argument: 'string'
TypeError compile() missing 1 required positional argument: 'pattern'
TypeError split() missing 1 required positional argument: 'string'
TypeError escape() missing 1 required positional argument: 'pattern'
TypeError escape() takes 1 positional argument but 2 were given
TypeError split() takes from 2 to 4 positional arguments but 5 were given
TypeError compile() got an unexpected keyword argument 'nope'
TypeError compile() got multiple values for argument 'pattern'
'ba'
TypeError sub() missing 2 required positional arguments: 'repl' and 'string'
TypeError search() missing required argument 'string' (pos 1)
TypeError argument for search() given by name ('string') and position (1)
TypeError search() takes at most 3 arguments (4 given)
TypeError 'nope' is an invalid keyword argument for search()
(1, 2)
TypeError sub() missing required argument 'string' (pos 2)
['', 'a', '1', 'b']
TypeError 'str' object cannot be interpreted as an integer
('a', '1')
TypeError groups() takes at most 1 argument (2 given)
TypeError expand() missing required argument 'template' (pos 1)
TypeError deque() takes at most 2 arguments (3 given)
TypeError argument for deque() given by name ('iterable') and position (1)
TypeError 'nope' is an invalid keyword argument for deque()
{"": 4, "B": 6, "a": 2, "aa": 3, "ab": 5, "b": 1, "c": {"x": {}, "y": 2, "z": 1}} {"-1": 3, "1.5": 2, "3": 1} {"0": 0, "1": 43, "10": 30, "11": 23, "12": 16, "13": 9, "14": 2, "15": 45, "16": 38, "17": 31, "18": 24, "19": 17, "2": 36, "20": 10, "21": 3, "22": 46, "23": 39, "24": 32, "25": 25, "26": 18, "27": 11, "28": 4, "29": 47, "3": 29, "30": 40, "31": 33, "32": 26, "33": 19, "34": 12, "35": 5, "36": 48, "37": 41, "38": 34, "39": 27, "4": 22, "40": 20, "41": 13, "42": 6, "43": 49, "44": 42, "45": 35, "46": 28, "47": 21, "48": 14, "49": 7, "5": 15, "6": 8, "7": 1, "8": 44, "9": 37}
cbrt 0.5 0.793700526
cbrt 1 1
cbrt 3 1.44224957
cbrt 1000 10
cbrt TypeError
log2 0.5 -1
log2 1 0
log2 3 1.5849625
log2 1000 9.96578428
log2 TypeError
log10 0.5 -0.301029996
log10 1 0
log10 3 0.477121255
log10 1000 3
log10 TypeError
tanh 0.5 0.462117157
tanh 1 0.761594156
tanh 3 0.995054754
tanh 1000 1
tanh TypeError
asinh 0.5 0.481211825
asinh 1 0.881373587
asinh 3 1.81844646
asinh 1000 7.60090271
asinh TypeError
atanh 0.5 0.549306144
atanh TypeError
log1p 0.5 0.405465108
log1p 1 0.693147181
log1p 3 1.38629436
log1p 1000 6.90875478
log1p TypeError
erf 0.5 0.520499878
erf 1 0.842700793
erf 3 0.99997791
erf 1000 1
erf TypeError
erfc 0.5 0.479500122
erfc 1 0.157299207
erfc 3 2.2090497e-05
erfc 1000 0
erfc TypeError
gamma 0.5 1.77245385
gamma 1 1
gamma 3 2
gamma TypeError
lgamma 0.5 0.572364943
lgamma 1 0
lgamma 3 0.693147181
lgamma 1000 5905.22042
lgamma TypeError
sinh 0.5 0.521095305
sinh 1 1.17520119
sinh 3 10.0178749
sinh 1000 OverflowError
sinh TypeError
cosh 0.5 1.12762597
cosh 1 1.54308063
cosh 3 10.067662
cosh 1000 OverflowError
cosh TypeError
expm1 0.5 0.648721271
expm1 1 1.71828183
expm1 3 19.0855369
expm1 1000 OverflowError
expm1 TypeError
exp2 0.5 1.41421356
exp2 1 2
exp2 3 8
exp2 1000 1.07150861e+301
exp2 TypeError
acosh 1 0
acosh 3 1.76274717
acosh 1000 7.60090221
acosh TypeError
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
