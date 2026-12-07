# module.__name__ is the module's name (it was an AttributeError), also under another name and through getattr.
import math
import mod187_named
import mod187_named as other

assert mod187_named.__name__ == "mod187_named"
assert other.__name__ == "mod187_named"
assert getattr(other, "__name__") == "mod187_named" and hasattr(other, "__name__")
assert math.__name__ == "math"
assert mod187_named.own_name() == "mod187_named"
def local():
    import mod187_named as m
    return m.__name__
assert local() == "mod187_named"
try:
    other.missing
    assert False
except AttributeError:
    pass
print("ok")
