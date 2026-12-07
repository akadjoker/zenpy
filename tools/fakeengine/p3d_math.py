# The `math` of the game scripts: the real functions plus the engine's extensions, with a seeded `random`.
# The runner rewrites `import math` to `import p3d_math as math` for both interpreters.
import math as _math
from p3d_values import Rng

pi = _math.pi
e = _math.e
tau = _math.tau
inf = _math.inf
nan = _math.nan
sin = _math.sin
cos = _math.cos
tan = _math.tan
asin = _math.asin
acos = _math.acos
atan = _math.atan
atan2 = _math.atan2
sqrt = _math.sqrt
exp = _math.exp
log = _math.log
log2 = _math.log2
log10 = _math.log10
pow = _math.pow
floor = _math.floor
ceil = _math.ceil
fabs = _math.fabs
fmod = _math.fmod
radians = _math.radians
degrees = _math.degrees
isnan = _math.isnan
isinf = _math.isinf
_rng = Rng(99)

def random(a=None, b=None):
    r = _rng.random()
    if a is None:
        return r
    if b is None:
        return r * a
    return a + r * (b - a)

def hypot(a, b):
    return _math.sqrt(a * a + b * b)

def cbrt(x):
    return x ** (1.0 / 3.0) if x >= 0 else -((-x) ** (1.0 / 3.0))

def round(x):
    return float(_math.floor(x + 0.5))

def abs(x):
    return x if x >= 0 else -x

def min(a, b):
    return float(a if a < b else b)

def max(a, b):
    return float(a if a > b else b)

def clamp(value, lo, hi):
    if value < lo:
        return float(lo)
    if value > hi:
        return float(hi)
    return float(value)

def lerp(a, b, t):
    return a + (b - a) * t

def smooth_step(a, b, t):
    t = clamp(t, 0.0, 1.0)
    t = t * t * (3.0 - 2.0 * t)
    return a + (b - a) * t

def ping_pong(t, length):
    if length == 0:
        return 0.0
    t = t % (length * 2.0)
    return length - abs(t - length)

def hermite(v1, t1, v2, t2, t):
    s = t * t
    c = s * t
    return v1 * (2 * c - 3 * s + 1) + t1 * (c - 2 * s + t) + v2 * (-2 * c + 3 * s) + t2 * (c - s)

def angle_delta(a, b):
    d = (b - a) % 360.0
    if d > 180.0:
        d -= 360.0
    return d

def lerp_angle(current, target, t):
    return current + angle_delta(current, target) * t
