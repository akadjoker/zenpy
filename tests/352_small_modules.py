# shlex, html, getopt, queue, types, warnings, pprint, StrEnum, TypedDict. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import getopt
import html
import pprint
import queue
import shlex
import types
import warnings
from enum import StrEnum, auto
from typing import TypedDict


def t(f):
    try:
        out(repr(f()))
    except Exception as e:
        out(type(e).__name__, e)


for text in ("a 'b c' \"d \\\" e\" f\\ g", "", "a#b # c", "x=\"\" ''", "a 'b", "tab\there", "\\"):
    t(lambda: shlex.split(text))
t(lambda: shlex.split("a # b", comments=True))
t(lambda: [shlex.quote(s) for s in ("a", "a b", "", "it's", "$x", "a/b.c")])
t(lambda: shlex.join(["ls", "-l", "a b"]))
t(lambda: (html.escape("<a href=\"x\">&'"), html.escape("\"", quote=False), html.unescape("&lt;b&gt; &amp;amp; &#65;&#x42; &nope;")))
for line, short, long in (("-a -b x -cy rest -d", "ab:c:", []), ("--foo --bar=1 --ba 2 z", "", ["foo", "bar="]), ("-x", "a", []), ("--no", "", ["foo"]),
                          ("-b", "b:", []), ("--foo=1", "", ["foo"]), ("--b", "", ["bar", "baz"]), ("-a -- -b", "ab", []), ("--bar", "", ["bar="])):
    t(lambda: getopt.getopt(line.split(), short, long))
t(lambda: getopt.gnu_getopt("a -x b -y1 c".split(), "xy:"))
q = queue.Queue(2)
q.put(1)
q.put(2)
out(q.full(), q.qsize(), q.get(), q.get_nowait(), q.empty())
try:
    q.get_nowait()
except queue.Empty as e:
    out("empty", type(e).__name__)
p = queue.PriorityQueue()
for x in ((2, "b"), (1, "z"), (3, "a")):
    p.put(x)
out([p.get() for _ in range(3)])
s = queue.LifoQueue()
s.put(1)
s.put(2)
out(s.get(), s.get())
n = types.SimpleNamespace(a=1, b="x")
n.c = None
out(n, n.a, n == types.SimpleNamespace(a=1, b="x", c=None), isinstance(t, types.FunctionType), isinstance(5, types.FunctionType))
with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter("always")
    warnings.warn("old", DeprecationWarning)
    warnings.warn("odd")
out([(w.category.__name__, str(w.message)) for w in seen])
with warnings.catch_warnings():
    warnings.simplefilter("error")
    try:
        warnings.warn("now")
    except UserWarning as e:
        out("raised", e)
data = {"name": "first_thing_here", "items": [{"id": i, "tags": ["red", "green", "blue"][:i]} for i in range(5)], "b": (1, 2), "a": {}, "one": (5,)}
for width in (80, 40, 200):
    out(pprint.pformat(data, width=width))
out(pprint.pformat({"b": 1, "a": [1, 2]}), pprint.pformat([1, "x", None]), pprint.pformat(list(range(40))), pprint.pformat({"b": 1, "a": 2}, sort_dicts=False), pprint.pformat([[1, 2], [3]], indent=4, width=10))


class Level(StrEnum):
    LOW = "low"
    HIGH = auto()


out(Level.LOW, Level.LOW == "low", f"{Level.HIGH:>6}", Level("high") is Level.HIGH, repr(Level.LOW), {Level.LOW: 1}["low"], "x" + Level.LOW, [str(c) for c in Level], sorted([Level.LOW, Level.HIGH]))


class Options(TypedDict):
    width: int


o: Options = {"width": 3}
out(o, Options({"width": 4}))

EXPECTED = r"""
['a', 'b c', 'd " e', 'f g']
[]
['a#b', '#', 'c']
['x=', '']
ValueError No closing quotation
['tab', 'here']
ValueError No escaped character
['a']
['a', "'a b'", "''", '\'it\'"\'"\'s\'', "'$x'", 'a/b.c']
"ls -l 'a b'"
('&lt;a href=&quot;x&quot;&gt;&amp;&#x27;', '"', '<b> &amp; AB &nope;')
([('-a', ''), ('-b', 'x'), ('-c', 'y')], ['rest', '-d'])
([('--foo', ''), ('--bar', '1'), ('--bar', '2')], ['z'])
GetoptError option -x not recognized
GetoptError option --no not recognized
GetoptError option -b requires argument
GetoptError option --foo must not have an argument
GetoptError option --b not a unique prefix
([('-a', '')], ['-b'])
GetoptError option --bar requires argument
([('-x', ''), ('-y', '1')], ['a', 'b', 'c'])
True 2 1 2 True
empty Empty
[(1, 'z'), (2, 'b'), (3, 'a')]
2 1
namespace(a=1, b='x', c=None) 1 True True False
[('DeprecationWarning', 'old'), ('UserWarning', 'odd')]
raised now
{'a': {},
 'b': (1, 2),
 'items': [{'id': 0, 'tags': []},
           {'id': 1, 'tags': ['red']},
           {'id': 2, 'tags': ['red', 'green']},
           {'id': 3, 'tags': ['red', 'green', 'blue']},
           {'id': 4, 'tags': ['red', 'green', 'blue']}],
 'name': 'first_thing_here',
 'one': (5,)}
{'a': {},
 'b': (1, 2),
 'items': [{'id': 0, 'tags': []},
           {'id': 1, 'tags': ['red']},
           {'id': 2,
            'tags': ['red', 'green']},
           {'id': 3,
            'tags': ['red',
                     'green',
                     'blue']},
           {'id': 4,
            'tags': ['red',
                     'green',
                     'blue']}],
 'name': 'first_thing_here',
 'one': (5,)}
{'a': {},
 'b': (1, 2),
 'items': [{'id': 0, 'tags': []}, {'id': 1, 'tags': ['red']}, {'id': 2, 'tags': ['red', 'green']}, {'id': 3, 'tags': ['red', 'green', 'blue']}, {'id': 4, 'tags': ['red', 'green', 'blue']}],
 'name': 'first_thing_here',
 'one': (5,)}
{'a': [1, 2], 'b': 1} [1, 'x', None] [0,
 1,
 2,
 3,
 4,
 5,
 6,
 7,
 8,
 9,
 10,
 11,
 12,
 13,
 14,
 15,
 16,
 17,
 18,
 19,
 20,
 21,
 22,
 23,
 24,
 25,
 26,
 27,
 28,
 29,
 30,
 31,
 32,
 33,
 34,
 35,
 36,
 37,
 38,
 39] {'b': 1, 'a': 2} [   [   1,
        2],
    [3]]
low True   high True <Level.LOW: 'low'> 1 xlow ['low', 'high'] [<Level.HIGH: 'high'>, <Level.LOW: 'low'>]
{'width': 3} {'width': 4}
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
