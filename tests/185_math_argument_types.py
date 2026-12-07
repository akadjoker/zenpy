# A math function given a value that is not a number raises TypeError (a string, None or a list was taken as 0),
# and a fixed-arity one given too few arguments raises instead of reading stale registers.
import math

def raises(f):
    try:
        f()
    except TypeError:
        return True
    return False

bad = ["4", None, [1], {}, "x"]
for v in bad:
    assert raises(lambda: math.sqrt(v)), v
    assert raises(lambda: math.floor(v)), v
    assert raises(lambda: math.sin(v)), v
    assert raises(lambda: math.atan2(v, 1)), v
    assert raises(lambda: math.atan2(1, v)), v
    assert raises(lambda: math.pow(v, 2)), v
    assert raises(lambda: math.log(v)), v
    assert raises(lambda: math.radians(v)), v
    assert raises(lambda: math.isnan(v)), v
    assert raises(lambda: math.modf(v)), v
    assert raises(lambda: math.isclose(v, 1)), v
for f in [lambda: math.clamp(5), lambda: math.lerp(1, 2), lambda: math.min(1), lambda: math.hermite(1, 2, 3, 4),
          lambda: math.isnan(), lambda: math.ldexp(1.0), lambda: math.clamp("a", 0, 1), lambda: math.random("a")]:
    assert raises(f)
assert math.sqrt(4) == 2.0 and math.sqrt(True) == 1.0 and math.floor(2.5) == 2 and math.clamp(5, 0, 3) == 3
assert math.lerp(0, 10, 0.5) == 5.0 and math.radians(180) == math.pi and not math.isnan(1)
assert 0.0 <= math.random() < 1.0 and 0.0 <= math.random(2) < 2.0 and 1.0 <= math.random(1, 2) < 2.0
print("ok")
