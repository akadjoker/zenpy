# J40 step 8e: min(x, y) and max(x, y) of two floats run in machine code while the global is still the builtin.
# The first one is kept unless the second is strictly smaller (min) or larger (max): a NaN on either side keeps
# the first, and -0.0 against 0.0 keeps the first. Anything else (ints, a rebound global) leaves to the
# interpreter. Expected values from CPython.
import math


def show(x):
    if x != x:
        return "nan"
    return "%.4f%s" % (x, "-" if math.copysign(1.0, x) < 0 else "+")


def pairs(n):
    nan = float("nan")
    xs = [1.0, -2.5, 0.0, -0.0, nan, 3.25, 3.25, -7.0]
    lo = []
    hi = []
    for i in range(n):
        a = xs[i % 8]
        b = xs[(i * 3 + 1) % 8]
        lo.append(show(min(a, b)))
        hi.append(show(max(a, b)))
    return lo[-16:], hi[-16:]


lo, hi = pairs(400)
print("min", lo)
print("max", hi)


# the clamp pattern, with an int now and then (leaves, the interpreter keeps the int)
def clamp(n):
    out = []
    t = 0.0
    for i in range(n):
        x = (i % 17) * 0.37 - 3.0
        if i % 50 == 0:
            x = i % 7 - 3
        c = max(-1.5, min(1.5, x))
        t += c
        if i % 97 == 0:
            out.append(c)
    return t, out


t, out = clamp(1000)
print("clamp %.6f" % t, out)


# min rebound to a script function in the middle of the loop, then back
real_min = min


def fake_min(a, b):
    return a + b


def rebound(n):
    global min
    t = 0.0
    for i in range(n):
        if i == n // 2:
            min = fake_min
        if i == n // 2 + 10:
            min = real_min
        t += min(i * 0.5, 7.0)
    return t


print("rebound %.3f" % rebound(400))


# inside a method run inline, with a virtual alive around it
class V:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def __add__(self, o):
        return V(self.x + o.x, self.y + o.y)

    def clamped(self, k):
        return V(max(-k, min(k, self.x)), max(-k, min(k, self.y)))


def vec(n):
    s = 0.0
    for i in range(n):
        p = V(i * 0.1 - 20.0, 15.0 - i * 0.07)
        q = (p + V(0.5, -0.5)).clamped(6.0)
        s += q.x * 3.0 + q.y + p.x
    return s


print("vec %.6f" % vec(600))
