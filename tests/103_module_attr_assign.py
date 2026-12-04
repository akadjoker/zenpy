# module.attr = v on an imported .py module works as in Python: the module's own
# functions see the new value, and what the module's functions change is what
# module.attr reads.
import mod103_helper as m

assert m.SCALE == 1 and m.scale() == 1
m.SCALE = 5
assert m.SCALE == 5
assert m.scale() == 5          # the module's function sees the assignment

m.SCALE += 2
assert m.SCALE == 7 and m.scale() == 7

m.names.append("a")
assert m.count_names() == 1

# the other way: the module changes its own global, the importer reads it
assert m.hits == 0
m.bump()
m.bump()
assert m.hits == 2
m.hits = 10
assert m.bump() == 11 and m.hits == 11

# a function can be replaced
def loud():
    return "HELLO"
m.greet = loud
assert m.greet() == "HELLO"

# a new attribute
m.extra = 3
assert m.extra == 3

# a plain dict still refuses attribute assignment
d = {}
try:
    d.x = 1
    assert False
except Exception:
    pass
print("ok")
