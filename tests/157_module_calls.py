import math
import os

total = 0.0
for i in range(10):
    total = total + math.sqrt(i * i) + math.floor(i + 0.5) + math.fabs(-i)
assert total == 45.0 + 45.0 + 45.0

assert math.atan2(1, 1) > 0.78 and math.hypot(3, 4) == 5.0
assert math.degrees(math.pi) == 180.0

try:
    math.nosuch(1)
    assert False
except AttributeError:
    pass

a, b = math.modf(2.5)
assert (a, b) == (0.5, 2.0)
assert os.path.exists(".") is True
print("ok")
