# closures: creating them, calling them, shared captured state
def make_counter(step):
    n = 0
    def inc():
        nonlocal n
        n += step
        return n
    return inc

def compose(f, g):
    return lambda x: f(g(x))

def apply(xs, f):
    out = []
    for x in xs:
        out.append(f(x))
    return out

def run():
    total = 0
    for i in range(500000):
        c = make_counter(i % 7 + 1)
        c()
        c()
        total = (total + c()) % 1000003
    counters = []
    for i in range(10):
        counters.append(make_counter(i))
    for i in range(4000000):
        total = (total + counters[i % 10]()) % 1000003
    base = []
    for i in range(1000):
        base.append(i)
    for k in range(1000):
        f = compose(lambda x: x + k, lambda x: x * 3)
        ys = apply(base, f)
        total = (total + ys[k] + ys[-1]) % 1000003
    print(total)

run()
