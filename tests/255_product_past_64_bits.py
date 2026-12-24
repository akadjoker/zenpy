# (a * b + c) % m and (h * p) & mask are exact when only the product passes 64 bits.
def lcg(seed, n):
    out = []
    for _ in range(n):
        seed = (seed * 25214903917 + 11) % (1 << 48)
        out.append(seed >> 16)
    return out


assert lcg(5, 4) == [1923744, 2816743950, 832832900, 735168418]


def fnv(text):
    h = 1469598103934665603
    for c in text:
        h = ((h ^ ord(c)) * 1099511628211) & 0x7FFFFFFFFFFFFFFF
    return h


assert fnv("zen") == 2932902537132517148
big = 4611686018427387904
m = 1000000007
xs = [(big * 7) % m, (big * -7) % m, (big * 7 - 5) // 9999991, (3 - big * 9) % 97, (big * 5) >> 40, (big * 6) >> 3 & 255]
assert xs == [19102007, 980898000, 3228183118263, 84, 20971520, 0]
assert (big * 3 * 5 + 1) % 1000003 == 565075
k = -9223372036854775807
assert (k * 9223372036854775807) % 998244353 == 857161893
assert ((k * k) ^ 12345) % 65537 == 61496

assert (4000000000000000037 * 6364136223846793005 + 1442695040888963407) % (2 ** 62) == 2865188038396535504
assert (k * 5 - 3) % (3 ** 20 - 1) == 97294962


def swap(a, b, n):
    r = 1
    while b:
        if b & 1:
            r = r * a % n
        a = a * a % n
        b >>= 1
    return r


assert swap(123456789012, 1000000005, 999999999989) == 253543647315
print("ok")
