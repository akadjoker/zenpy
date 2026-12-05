# closures and nested functions (bug 9, 17)
def adder(n):
    def add(x): return x + n
    return add
print(adder(1)(10), adder(2)(10))
def counter():
    n = 0
    def inc():
        nonlocal n
        n += 1
        return n
    return inc
c = counter(); d = counter()
print(c(), c(), c(), d())
def late():
    x = 1
    def get(): return x
    x = 2
    return get()
print(late())
def assigned_after():
    def inner():
        return f + 1
    f = 10
    return inner()
print(assigned_after())
def mutual():
    def even(n): return True if n == 0 else odd(n - 1)
    def odd(n): return False if n == 0 else even(n - 1)
    return even(10)
print(mutual())
def recur():
    def fact(n): return 1 if n < 2 else n * fact(n - 1)
    return fact(5)
print(recur())
def three():
    a = 1
    def two():
        b = 2
        def one():
            c = 3
            return a * 100 + b * 10 + c
        return one()
    return two()
print(three())
def deep_write():
    a = 0
    def mid():
        def low():
            nonlocal a
            a += 5
        low(); low()
    mid()
    return a
print(deep_write())
def loop_capture():
    fs = []
    for i in range(3):
        fs.append(lambda: i)
    return [f() for f in fs]
print(loop_capture())
def loop_default():
    fs = []
    for i in range(3):
        fs.append(lambda i=i: i)
    return [f() for f in fs]
print(loop_default())
def comp_capture():
    fs = [lambda: i for i in range(3)]
    return [f() for f in fs]
print(comp_capture())
def while_capture():
    fs = []
    i = 0
    while i < 3:
        j = i * 10
        def g(): return j
        fs.append(g)
        i += 1
    return [f() for f in fs]
print(while_capture())
def for_body_local():
    fs = []
    for i in range(3):
        j = i * 10
        fs.append(lambda: j)
    return [f() for f in fs]
print(for_body_local())
def in_try():
    try:
        v = 41
        def get(): return v + 1
    finally:
        pass
    other = 1000
    junk = [other, other + 1]
    return get()
print(in_try())
def in_try_raise():
    keep = None
    try:
        v = 41
        def get(): return v + 1
        keep = get
        raise ValueError("x")
    except ValueError:
        a = 7; b = 8; c = 9
        return [keep(), a, b, c]
print(in_try_raise())
def in_try_raise_after():
    fs = []
    try:
        w = "inside"
        fs.append(lambda: w)
        raise KeyError("k")
    except KeyError:
        pass
    z1 = 1; z2 = 2; z3 = 3
    return [fs[0](), z1 + z2 + z3]
print(in_try_raise_after())
def in_except():
    try:
        raise ValueError("boom")
    except ValueError as e:
        msg = str(e)
        def get(): return msg
    x = 123; y = 456
    return [get(), x, y]
print(in_except())
def in_with():
    class C:
        def __enter__(self): return 5
        def __exit__(self, a, b, c): return False
    with C() as r:
        s = r * 2
        def get(): return s + r
    q = 99; t = 98
    return [get(), q, t]
print(in_with())
def in_if():
    if True:
        y = 5
        def get(): return y
    y = 6
    return get()
print(in_if())
def captured_param(p):
    def set_(v):
        nonlocal p
        p = v
    set_(p * 2)
    return p
print(captured_param(21))
def shared():
    n = 0
    def a():
        nonlocal n
        n += 1
    def b(): return n
    a(); a()
    n += 10
    a()
    return b()
print(shared())
G = 1
def use_global():
    def inner():
        global G
        G = 50
    inner()
    return G
print(use_global(), G)
def unbound():
    x = 1
    def inner():
        y = x
        return y
    return inner()
print(unbound())
def assign_local():
    x = 1
    def inner():
        x = 2
        return x
    return [inner(), x]
print(assign_local())
def gen_closure():
    k = 3
    def gen():
        for i in range(k): yield i * k
    return list(gen())
print(gen_closure())
def method_closure(base):
    class C:
        def get(self): return base + 1
    return C().get()
print(method_closure(10))
class M:
    def __init__(self): self.v = 3
    def make(self):
        def inner(): return self.v * 2
        return inner
print(M().make()())
def two_levels(a):
    return lambda b: lambda c: a + b + c
print(two_levels(1)(2)(3))
def capture_many():
    a, b, c = 1, 2, 3
    fs = [lambda: a, lambda: b, lambda: c]
    a = 10; c = 30
    return [f() for f in fs]
print(capture_many())
def error_in_closure():
    z = [1]
    def bad(): return z[5]
    try:
        bad()
    except IndexError:
        z.append(2)
    return z
print(error_in_closure())
