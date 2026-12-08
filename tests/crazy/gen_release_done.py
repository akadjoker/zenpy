# A finished generator frees its stack at once: what it left behind must still work. Closures made inside it read
# its locals after it ended, values it yielded stay alive, a finished one keeps raising StopIteration, and 300000
# generator expressions run in a loop.
def maker(n):
    total = 0
    fs = []
    for i in range(n):
        total += i
        fs.append(lambda k=i: k + total)
        yield i
    fs.append(lambda: total * 2)
    yield fs

g = maker(4)
items = list(g)
fs = items[-1]
print(items[:-1], [f() for f in fs])
try:
    next(g)
except StopIteration:
    print("done stays done")

def counter():
    c = 0
    def bump():
        nonlocal c
        c += 1
        return c
    yield bump
    yield bump()
bumps = list(counter())
print(bumps[1], bumps[0](), bumps[0]())

def fin():
    try:
        yield 1
        yield 2
    finally:
        print("finally ran")
print(list(fin()))

def bad():
    yield 1
    raise ValueError("inside")
gb = bad()
print(next(gb))
try:
    next(gb)
except ValueError as e:
    print("raised", e)
print(next(gb, "exhausted"))

acc = 0
for k in range(300000):
    acc += sum(x for x in (k, 1, 2))
print(acc)
def twice():
    for x in range(3):
        yield x * 2
keep = [twice() for _ in range(1000)]
print(sum(sum(g2) for g2 in keep))
