# list and dict work
def run():
    seed = 1
    total = 0
    check = 0
    for round in range(10):
        xs = []
        for i in range(150000):
            seed = (seed * 1103515245 + 12345) % 2147483648
            xs.append(seed // 65536)
        d = {}
        for v in xs:
            d[v] = d.get(v, 0) + 1
        for k in range(32768):
            if k in d:
                total = (total + d[k] * k) % 1000000007
        names = {}
        for i in range(0, 150000, 7):
            names["k" + str(xs[i] % 500)] = i
        xs.sort()
        stack = []
        for v in xs:
            stack.append(v)
        while len(stack) > 0:
            check = (check * 31 + stack.pop()) % 1000000007
        check = (check + len(d) + len(names) + xs[0] + xs[-1]) % 1000000007
    print(total, check)

run()
