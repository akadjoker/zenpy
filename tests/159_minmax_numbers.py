# max/min of plain numbers skip the list the general path builds; every result matches the general one
nan = float("nan")
assert (max(1, 2), min(1, 2), max(1.5, 2), min(2, 1.5)) == (2, 1, 2, 1.5)
assert [str(v) for v in (max(2, 2.0), max(2.0, 2), min(2, 2.0), min(2.0, 2))] == ["2", "2.0", "2", "2.0"]
assert (max(1, 3, 2), min(4, 1, 9, 3), max(-1, -5), min(0.5, 0.25, 7)) == (3, 1, -1, 0.25)
assert [str(v) for v in (max(nan, 1), max(1, nan), min(nan, 1), min(1, nan), max(1, nan, 3))] == ["nan", "1", "nan", "1", "3"]
assert max(True, 0) is True and min(1, True) == 1
assert (max("a", "b"), max([1, 2], [1, 3])) == ("b", [1, 3])
assert max(2 ** 53, 2 ** 53 + 1) == 2 ** 53 + 1
assert (max(2 ** 60, 1), min(2 ** 60, 1.5)) == (2 ** 60, 1.5)
assert (max(1, 2, key=lambda v: -v), max([3, 1, 2]), min([3, 1, 2]), max([], default=7)) == (1, 3, 1, 7)
try:
    max(1, "a")
    assert False
except TypeError:
    pass

import math
def calls():
    t = 0.0
    for i in range(20):
        t += math.sqrt(i * i) + math.floor(i + 0.5) + math.fabs(-i) + math.hypot(3, 4)
    return t
assert calls() == 190.0 * 3 + 100.0
