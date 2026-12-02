# Each imported module has its own globals: two modules with the same names
# (a variable, a function, a class, an enum, a global written by a function)
# keep them apart, and the importer's names do not reach into a module.
import mod93_a
import mod93_b
from mod93_a import make as a_make, W as a_W

assert mod93_a.make() == 11
assert mod93_b.make() == 202
assert a_make() == 11 and a_W == 1
assert mod93_a.calls_draw() == "a" and mod93_b.calls_draw() == "b"
assert mod93_a.bump() == 1 and mod93_a.bump() == 2 and mod93_b.bump() == 101
assert mod93_a.tag() == "a3" and mod93_b.tag() == "b3"
assert mod93_a.kind() == 1 and mod93_b.kind() == 2
assert mod93_a.Box().get() == 11 and mod93_b.Box().get() == 202

# The importer's own W does not change the module's.
W = 99
assert mod93_a.make() == 11 and W == 99

from mod93_b import *
assert W == 2 and make() == 202 and calls_draw() == "b"
print("ok")
