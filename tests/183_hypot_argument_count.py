# math.hypot takes any number of coordinates, as in Python 3.8+ (it used to compute from whatever the registers held).
import math

assert math.hypot(3, 4) == 5.0
assert math.hypot(3, 4, 12) == 13.0
assert math.hypot(-3) == 3.0
assert math.hypot() == 0.0
assert math.hypot(0, 0, 0) == 0.0
assert math.hypot(1e300, 1e300, 1e300) == 1.7320508075688774e300
assert math.hypot(1e-300, 1e-300) > 0.0
assert math.hypot(2, 3, 6, 0) == 7.0
assert math.hypot(True, 0) == 1.0
assert math.isinf(math.hypot(float("inf"), float("nan"), 1))
assert math.isnan(math.hypot(float("nan"), 1, 2))
xs = [1, 2, 2]
assert math.hypot(*xs) == 3.0
try:
    math.hypot(1, "2")
    assert False
except TypeError:
    pass
print("ok")
