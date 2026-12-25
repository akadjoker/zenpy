# `from pk import x` where x is a module of the folder pk, `from . import x` and `from ..y import z` inside a package,
# and sets that grow and shrink in place.
from modules.folder406 import names, late
from modules.folder406.deeper import bottom
from modules.folder404.inner import bottom as plain
import modules.folder406.first as first

print(names, late.late, first.runs)
print(bottom.total(), plain.deep)
try:
    from . import nothing
except ImportError as error:
    print(error)
try:
    from .first import one
except ImportError as error:
    print(error)
try:
    from modules.folder406 import absent
except ImportError as error:
    print(str(error).split(" (")[0].split(";")[0])

s = t = {1, 2, 3}
s |= {3, 4}
s |= s
print(sorted(t), s is t)
s -= {1, 9}
print(sorted(t), s is t)
s -= {2, 3, 4, 5, 6, 7}
print(t, s is t)
s |= {"a"}
s ^= {"a", "b"}
s &= {"b"}
print(t)
s -= s
print(t, len(t))
seen = set()
for i in range(30000):
    seen |= {i}
for i in range(0, 30000, 2):
    seen -= {i}
print(len(seen), sum(seen))
try:
    from math import zork
except ImportError as e: print(str(e).split(" (")[0].split(";")[0])
try:
    from textwrap import dedent, zork
except ImportError as e: print(str(e).split(" (")[0].split(";")[0])
