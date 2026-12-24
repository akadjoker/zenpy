# J59: hashes and masks, where one side of & | ^ is a constant
def fnv(data):
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h
def xorshift(n):
    x = 0x12345678
    s = 0
    for i in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        if x & 1:
            s += x & 0xFF
        else:
            s ^= 0x5A
        s = s | 0x100
    return x, s
def run():
    data = [(i * 37) & 0xFF for i in range(1000)]
    t = 0
    for r in range(1500):
        t ^= fnv(data) & 0xFFFF
    return t, xorshift(1000000)
print(run())
