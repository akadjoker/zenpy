# `while` loops enter the JIT at their back edge (J40): same values as the interpreter. Run with ZEN_JIT_THRESHOLD=1
# and the default in a ZEN_JIT build. Values from CPython.
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

def plain(n):
    s = 0
    i = 0
    while i < n:
        s = (s + i * i) % 1000003
        i += 1
    return s
check(plain(5000), 42538)

def brk_cont(n):
    s = 0
    i = 0
    while True:
        i += 1
        if i > n:
            break
        if i % 3 == 0:
            continue
        s += i
    return [s, i]
check(brk_cont(3000), [3000000, 3001])

def types_change(n):
    x = 0
    i = 0
    while i < n:
        if i == n // 2:
            x = x + 0.5
        x = x + 1
        i += 1
    return x
check(types_change(3000), 3000.5)

def to_string(n):
    x = 0
    i = 0
    out = []
    while i < n:
        if i == n - 2:
            x = "s"
        x = x + ("a" if isinstance(x, str) else 1)
        i += 1
    return x
check(to_string(2000), "saa")

def raises(n):
    i = 0
    caught = 0
    s = 0
    while i < n:
        i += 1
        try:
            s += 100 // (i % 50)
        except ZeroDivisionError:
            caught += 1
    return [s, caught]
check(raises(5000), [43000, 100])

def nested(n):
    s = 0
    i = 0
    while i < n:
        j = 0
        while j < i % 10:
            s += i * j
            j += 1
        i += 1
    return s
check(nested(2000), 24054000)

def dispatch(n):
    code = [0, 1, 0, 2, 1, 3, 4]
    pc = 0
    acc = 0
    x = 0
    steps = 0
    while steps < n:
        op = code[pc]
        pc += 1
        if op == 0:
            x += 1
        elif op == 1:
            acc = (acc + x) % 1009
        elif op == 2:
            x = x * 3 % 101
        elif op == 3:
            acc ^= x
        else:
            pc = 0
        steps += 1
    return [acc, x, pc]
check(dispatch(20000), [110, 2, 1])

def floats(n):
    x = 1.0
    k = 0
    while x < n:
        x = x * 1.001 + 0.01
        k += 1
    return [k, round(x, 6)]
check(floats(1000.0), [4523, 1000.939403])

def gen(n):
    i = 0
    while i < n:
        yield i * 2
        i += 1
check(sum(gen(3000)), 8997000)

class P:
    def __init__(self, v):
        self.v = v

def objs(n):
    ps = [P(i) for i in range(10)]
    i = 0
    t = 0
    while i < n:
        p = ps[i % 10]
        p.v = p.v + 1
        t += p.v
        i += 1
    return t
check(objs(3000), 465000)

def ret_inside(xs, want):
    i = 0
    while i < len(xs):
        if xs[i] == want:
            return i
        i += 1
    return -1
big = list(range(5000))
check(ret_inside(big, 4321), 4321)
check(ret_inside(big, -5), -1)

def none_loop(n):
    node = None
    i = 0
    while i < n:
        node = [i, node]
        i += 1
    c = 0
    while node is not None:
        c += node[0]
        node = node[1]
    return c
check(none_loop(3000), 4498500)
print("ok")
