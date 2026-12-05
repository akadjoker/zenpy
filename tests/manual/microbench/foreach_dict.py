# Cost of one step of `for k in d` and `for v in s` (J23 bug 21: size check per step).
d = {}
s = set()
for i in range(1000):
    d[i] = i
    s.add(i)

def run():
    n = 0
    for r in range(10000):
        for k in d:
            n += k
        for v in s:
            n += v
    return n

print(run())
