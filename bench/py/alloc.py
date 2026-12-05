# allocation heavy: many short-lived small lists and a few long-lived ones
def make(depth):
    if depth == 0:
        return [None, None]
    return [make(depth - 1), make(depth - 1)]

def check(t):
    if t[0] is None:
        return 1
    return 1 + check(t[0]) + check(t[1])

def run():
    long_lived = make(16)
    total = 0
    for depth in range(4, 17, 2):
        n = 1 << (16 - depth + 2)
        for i in range(n):
            total += check(make(depth))
    for i in range(300000):
        d = {"id": i, "name": "n" + str(i), "pos": [i, i + 1]}
        total += d["pos"][1] - d["id"]
    print(total, check(long_lived))

run()
