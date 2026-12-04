# The AttributeError of a module says what the module has.
import json
import math
import os

def message(code):
    try:
        eval(code)
    except Exception as e:
        return str(e)
    return ''

m = message("json.dumpz({})")
assert m.startswith("module 'json' has no attribute 'dumpz'; it has: "), m
for name in ["parse", "stringify", "loads", "dumps"]:
    assert name in m, (name, m)

# reading the name, not calling it
m = message("json.nope")
assert m.startswith("module 'json' has no attribute 'nope'; it has: ") and "dumps" in m, m

# every module, not only json
m = message("os.nope()")
assert "module 'os' has no attribute 'nope'; it has: " in m and "getcwd" in m, m
m = message("math.nope(1)")
assert "module 'math' has no attribute 'nope'; it has: " in m and "sqrt" in m and "pi" in m, m

# a script module too
def f():
    return 1
print("module attribute error OK")
