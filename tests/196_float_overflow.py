# A float result too large for a double is an OverflowError, as in CPython, not a silent inf.
import math
def err(f):
    try:
        f()
    except OverflowError as e:
        return "OverflowError"
    except ValueError as e:
        return "ValueError"
    return "none"
assert err(lambda: 10.0 ** 400) == "OverflowError"
assert err(lambda: pow(2.0, 2000)) == "OverflowError"
assert err(lambda: math.pow(10.0, 400)) == "OverflowError"
assert err(lambda: math.exp(1000)) == "OverflowError"
assert err(lambda: math.sinh(1000)) == "OverflowError"
assert err(lambda: math.cosh(-1000)) == "OverflowError"
assert err(lambda: math.exp2(5000)) == "OverflowError"
assert err(lambda: math.pow(0.0, -1.0)) == "ValueError"
assert math.exp(-1000) == 0.0 and 2.0 ** -2000 == 0.0 and 1.5 ** 2 == 2.25
assert math.isinf(float("inf") ** 2) and math.isinf(math.exp(float("inf")))
print("ok")
