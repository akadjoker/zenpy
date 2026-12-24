# J53: LCG and string-hash style loops (MULK + ADDK + mask/mod), no overflow
def lcg(seed, n):
    x = seed
    acc = 0
    for k in range(n):
        x = (x * 1103515245 + 12345) % 2147483648
        acc = (acc + x) & 0xFFFFFFFF
    return acc

def fnv(n):
    h = 2166136261
    for k in range(n):
        h = ((h ^ (k & 255)) * 16777619) & 0xFFFFFFFF
    return h

def poly_hash(s, reps):
    h = 0
    for r in range(reps):
        for ch in s:
            h = (h * 31 + ord(ch)) % 1000000007
    return h

print(lcg(42, 10000000))
print(fnv(10000000))
print(poly_hash("the quick brown fox jumps over the lazy dog", 100000))
