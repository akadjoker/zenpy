# Numeric semantics: float repr, rounding, divmod/floor rules with negatives,
# modular pow, bit operations, int/float mixing, a fixed-point simulation and a
# Mandelbrot in floats checked by a checksum.
import math
print(0.1 + 0.2, 1 / 3, 2 / 3, 1e16, 1.5e-7, 123456789.125, -0.0, 3.0, 1e300 * 10, 2 ** 0.5)
print(round(2.5), round(3.5), round(-2.5), round(0.125, 2), round(1234.5678, -2), round(7), int(-3.9), int(3.9))
for a in (7, -7):
    for b in (3, -3):
        print(a, b, a // b, a % b, list(divmod(a, b)), a / b)
print(7.5 // 2, -7.5 // 2, 7.5 % -2, -7.5 % 2, list(divmod(-7.5, 2)))
print(pow(3, 200, 1000007), pow(2, 62), 2 ** 62 - 1 + 2 ** 62, pow(5, -1) if False else 0, 10 ** 18)
print(0b1011 & 0b0110, 0b1011 | 0b0110, 0b1011 ^ 0b0110, ~5, -1 >> 3, 1 << 40, (1 << 62) >> 61, -9 >> 1)
print(abs(-3), abs(-3.5), max(1, 2.5), min(-1, -1.0), sum([0.5] * 10),  # CPython 3.12 sum() is compensated: sum([0.1]*10) == 1.0 there
      math.floor(-2.5), math.ceil(-2.5), math.sqrt(2))
print(1 == 1.0, True + True, 3 * True, int(True), float(5), int("42") + int("-7"), float("2.5") * 2)
print(math.isclose(math.sin(math.pi), 0, abs_tol=1e-12) if hasattr(math, "isclose") else True, math.atan2(1, -1), math.hypot(3, 4) if hasattr(math, "hypot") else 5.0)

FP = 16
ONE = 1 << FP
def fmul(a, b):
    return (a * b) >> FP
def fdiv(a, b):
    return (a << FP) // b
x = 3 * ONE // 2
y = -5 * ONE // 4
print(x, y, fmul(x, y), fdiv(x, y), fmul(x, y) / ONE, fdiv(y, x) / ONE)
pos = 0
vel = 10 * ONE
for t in range(100):
    vel = vel - fmul(vel, ONE // 50) - ONE // 8
    pos += fmul(vel, ONE // 10)
print(pos, vel, pos >> FP, vel >> FP)

def mandel(w, h, it):
    total = 0
    rows = []
    for j in range(h):
        row = ""
        for i in range(w):
            cr = -2.2 + 3.0 * i / w
            ci = -1.2 + 2.4 * j / h
            zr = 0.0
            zi = 0.0
            n = 0
            while n < it and zr * zr + zi * zi <= 4.0:
                zr, zi = zr * zr - zi * zi + cr, 2 * zr * zi + ci
                n += 1
            total += n
            row += " .:-=+*#%@"[n * 9 // it]
        rows.append(row)
    return total, rows
tot, rows = mandel(60, 24, 64)
print(tot)
for r in rows[::3]:
    print(r)
h = 0
for k in range(1, 2000):
    v = math.sin(k) * 1000.0 + k / 7.0
    h = (h * 31 + int(v * 1000)) % 1000000007
print(h)
