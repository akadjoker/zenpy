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

dist = _math.dist
fsum = _math.fsum
copysign = _math.copysign
isclose = _math.isclose
isfinite = _math.isfinite
trunc = _math.trunc
gcd = _math.gcd
prod = _math.prod

def _like_zenpy():
    """zenpy gives nan/inf where CPython raises (docs/zenpy_python_compat.md): give the same under CPython."""
    nan = _math.nan
    inf = _math.inf

    def sqrt(x):
        return nan if x < 0 else _math.sqrt(x)

    def asin(x):
        return nan if x < -1 or x > 1 else _math.asin(x)

    def acos(x):
        return nan if x < -1 or x > 1 else _math.acos(x)

    def log(x, base=None):
        if x < 0:
            return nan
        if x == 0:
            return -inf
        return _math.log(x) if base is None else _math.log(x, base)

    def log10(x):
        return nan if x < 0 else (-inf if x == 0 else _math.log10(x))

    def log2(x):
        return nan if x < 0 else (-inf if x == 0 else _math.log2(x))

    def fmod(x, y):
        return nan if y == 0 else _math.fmod(x, y)

    def exp(x):
        return inf if x > 709.78 else _math.exp(x)

    def dist(p, q):
        top = 0.0
        for a, b in zip(p, q):
            d = _math.fabs(a - b)
            if d > top:
                top = d
        if top == 0.0 or _math.isinf(top) or _math.isnan(top):
            return top
        total = 0.0
        for a, b in zip(p, q):
            total += ((a - b) / top) * ((a - b) / top)
        return _math.sqrt(total) * top

    return [sqrt, asin, acos, log, log10, log2, fmod, exp, dist]

try:
    _math.sqrt(-1.0)
except ValueError:
    sqrt, asin, acos, log, log10, log2, fmod, exp, dist = _like_zenpy()

