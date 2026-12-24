# J53: int * int past 64 bits is an OverflowError, on every path of `*`. CPython has big integers: there the
# product is just larger, so the test asks for "raised or exact".
BIG = 2 ** 40
MAX = 9223372036854775807
MIN = -MAX - 1

def over(f):
    try:
        r = f()
    except OverflowError:
        return True
    return r > MAX or r < MIN

def mul(a, b):
    return a * b

class Box:
    def __init__(self, x, vx):
        self.x = x
        self.vx = vx
    def step(self, dt):
        self.x = self.x + self.vx * dt
        return self.x
    def times(self, k):
        return self.vx * k

def aug(a, b):
    a *= b
    return a

G = 1
def aug_global(k):
    global G
    G = BIG
    G *= k
    return G

# the edge fits
assert mul(MAX, 1) == MAX and mul(MIN, 1) == MIN and mul(MAX, -1) == -MAX and mul(MIN, 0) == 0
assert mul(4294967296, 2147483647) == 9223372032559808512 and mul(-4294967296, 2147483648) == MIN
assert mul(3037000499, 3037000499) == 9223372030926249001
x = 4611686018427387904
assert x * -2 == MIN and -2 * x == MIN and (x - 1) * 2 == 9223372036854775806

assert over(lambda: mul(BIG, BIG))
assert over(lambda: mul(MIN, -1)) and over(lambda: mul(-1, MIN))
assert over(lambda: mul(3037000500, 3037000500))
assert over(lambda: x * 2) and over(lambda: 2 * x)              # small constant
assert over(lambda: x * 1000003) and over(lambda: 1000003 * x)  # constant from the table
assert over(lambda: Box(1, BIG).step(BIG))                      # self.x = self.x + self.vx * dt
assert over(lambda: Box(1, BIG).times(BIG))                     # self.vx * k
assert over(lambda: aug(BIG, BIG)) and over(lambda: aug_global(BIG))
assert over(lambda: -BIG * BIG)
assert mul(True, True) == 1 and mul(MAX, True) == MAX and mul(3, 1.5) == 4.5 and mul(BIG, 1e30) > 1e40

# a target keeps its value when the product does not fit
b = Box(5, BIG)
try:
    b.step(BIG)
except OverflowError:
    assert b.x == 5

# a hash with a mask before the product is the same in both
def fnv(text):
    h = 2166136261
    for c in text:
        h = ((h ^ ord(c)) * 16777619) & 0xFFFFFFFF
    return h
assert fnv("zenpy") == 3191923741
print("ok")
