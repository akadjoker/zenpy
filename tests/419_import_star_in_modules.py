# `from x import *` inside a module binds names of that module alone: two modules that do it with a name in common, the
# builtins and the program each keep theirs.
OUT = "program"
lines = []
def show(*values):
    lines.append(" ".join(str(v) for v in values))
from folder419 import uses_first, uses_second, first
show(uses_first.OUT, uses_second.OUT, OUT)
show(uses_first.early(), uses_second.early())
show(max(1, 2), uses_first.biggest(), uses_second.biggest())
show(uses_first.Child().who(), uses_second.Child().who(), uses_first.Child.copied)
show(uses_first.Child().names(), list(uses_first.gen()))
show(uses_first.has_hidden(), uses_first.Base.kind, uses_second.Base.kind)
try:
    show(answer)
except NameError:
    show("answer is not a name of the program")

# a copy: neither module sees the other's assignment
first.set_out("changed")
show(first.OUT, uses_first.OUT, uses_first.early())
uses_first.change("mine")
show(first.OUT, uses_first.OUT, uses_first.early(), uses_second.OUT)
uses_first.OUT = "from outside"
show(uses_first.early(), uses_first.Child().names())

from folder419 import through, both, uses_math
show(through.again(), through.OUT, through.answer())
show(both.both(), both.OUT)
show(pow(2, 5, 7), uses_math.power(), uses_math.pow(2, 2))

# a name another module only mentions, in a function nobody calls, does not hide the one star_folk has
from folder419.star_folk import ORANGE
from folder419 import star_held, star_folk, star_kit
show(ORANGE, star_held.SEEN, star_folk.WOOD_, hasattr(star_kit, "WOOD_"))
show([n for n in dir(uses_math) if n in ("math", "floor", "power")], hasattr(star_folk, "folder419.star_fleet"))

# in the program: its own globals
from folder419.second import *
show(OUT, answer(), uses_first.early()[0])

expected = [
    'first second program',
    "('first', 7) ('second', 8)",
    '2 first max 2',
    'child of first child of second first',
    "('first', ['first'], 'first', 'firstfirstfirst') ['first', 'first']",
    'no _hidden first base second base',
    'answer is not a name of the program',
    "changed first ('first', 7)",
    "changed mine ('mine', 7) second",
    "('from outside', 7) ('from outside', ['from outside'], 'from outside', 'from outsidefirstfirst')",
    "(('from outside', 7), 'from outside', 'child of first', 'firstfirst') from outside 7",
    "('second', 8, 'first max', 'second base') second",
    '4 (8.0, 2) 4.0',
    '1 1 1 False',
    "['floor', 'power'] False",
    'second 8 from outside',
]
assert len(lines) == len(expected)
for got, want in zip(lines, expected):
    assert got == want, got + " != " + want
print("ok")
