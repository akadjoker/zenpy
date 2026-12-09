# A range prints as in CPython and type() names it; isinstance(r, range) holds.
r = range(1, 9, 2)
assert str(r) == "range(1, 9, 2)" and repr(range(3)) == "range(0, 3)"
assert f"{range(-3, 4)}" == "range(-3, 4)" and "%s" % range(0, 10, -1) == "range(0, 10, -1)"
assert str([range(2)]) == "[range(0, 2)]"
assert type(r).__name__ == "range"
assert isinstance(r, range) and not isinstance([1], range) and not isinstance(r, list)
print("ok")
