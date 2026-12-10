# JIT stress: hot code whose types, callees and control flow change after it was compiled.
# Same output in CPython and zen (JIT off, threshold 1, default threshold, GC stress).


class Vec:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def __add__(self, o):
        return Vec(self.x + o.x, self.y + o.y)

    def __sub__(self, o):
        return Vec(self.x - o.x, self.y - o.y)

    def __mul__(self, k):
        return Vec(self.x * k, self.y * k)

    def __neg__(self):
        return Vec(-self.x, -self.y)

    def dot(self, o):
        return self.x * o.x + self.y * o.y

    def __repr__(self):
        return "Vec(%s, %s)" % (self.x, self.y)


class Shape:
    def __init__(self, name):
        self.name = name

    def area(self):
        return 0

    def scale(self, k):
        return self


class Rect(Shape):
    def __init__(self, w, h):
        Shape.__init__(self, "rect")
        self.w = w
        self.h = h

    def area(self):
        return self.w * self.h

    def scale(self, k):
        return Rect(self.w * k, self.h * k)


class Circle(Shape):
    def __init__(self, r):
        Shape.__init__(self, "circle")
        self.r = r

    def area(self):
        return 3.0 * self.r * self.r


class Tri(Rect):
    def area(self):
        return Rect.area(self) / 2


def sum_list(xs):
    s = 0
    for x in xs:
        s = s + x
    return s


def accumulate(n, step):
    # step changes type between calls: int, float, then a string
    acc = step
    n = n - 1
    i = 0
    while i < n:
        acc = acc + step
        i += 1
    return acc


def mixed_loop(n):
    # the type of v changes inside the same hot loop
    out = []
    v = 0
    for i in range(n):
        if i == n // 2:
            v = 0.5
        if i == n - 3:
            v = "s"
        if isinstance(v, str):
            v = v + "x"
        else:
            v = v + i
        if i % 97 == 0 or i > n - 5:
            out.append(v)
    return out


def total_area(shapes):
    t = 0
    for s in shapes:
        t += s.area()
    return t


def safe_div(a, b):
    try:
        return a // b
    except ZeroDivisionError:
        return -1


def div_loop(n):
    s = 0
    for i in range(n):
        s += safe_div(1000 + i, i % 7 - 3)
    return s


def raise_in_hot(n):
    caught = 0
    total = 0
    for i in range(n):
        try:
            if i % 50 == 49:
                raise ValueError("v%d" % i)
            total += i
        except ValueError as e:
            caught += 1
            if caught == 3:
                total += len(str(e))
    return total, caught


def index_errors(xs, n):
    bad = 0
    s = 0
    for i in range(n):
        try:
            s += xs[i % (len(xs) + 2)]
        except IndexError:
            bad += 1
    return s, bad


def attr_errors(objs):
    found = 0
    missing = 0
    for o in objs:
        try:
            found += o.r
        except AttributeError:
            missing += 1
    return found, missing


def gen_squares(n):
    for i in range(n):
        yield i * i


def gen_consumer(n):
    s = 0
    for k in range(n):
        for sq in gen_squares(k % 10):
            s += sq
    return s


def make_counter(start):
    box = [start]

    def inc(d):
        box[0] = box[0] + d
        return box[0]
    return inc


def closures(n):
    fs = [make_counter(i) for i in range(5)]
    s = 0
    for i in range(n):
        s += fs[i % 5](i % 3)
    return s, [f(0) for f in fs]


def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)


def ackermann(m, n):
    if m == 0:
        return n + 1
    if n == 0:
        return ackermann(m - 1, 1)
    return ackermann(m - 1, ackermann(m, n - 1))


def break_else(n):
    found = []
    for a in range(2, n):
        prime = True
        for b in range(2, a):
            if a % b == 0:
                prime = False
                break
        if prime:
            found.append(a)
    return found


def nested_continue(n):
    s = 0
    i = 0
    while True:
        i += 1
        if i > n:
            break
        if i % 3 == 0:
            continue
        j = 0
        while j < i % 7:
            j += 1
            if j == 4:
                continue
            s += i * j
    return s


COUNTER = 0
SCALE = 2


def use_global(n):
    global COUNTER
    for i in range(n):
        COUNTER = COUNTER + SCALE
    return COUNTER


def rebind_global():
    global SCALE
    SCALE = 2.5


def vec_walk(n):
    p = Vec(0, 0)
    v = Vec(1, 2)
    for i in range(n):
        p = p + v * 0.5
        if i % 10 == 0:
            v = -v
        if i == n // 2:
            v = Vec(0.25, -0.75)
    return p


def poly_dot(n):
    a = Vec(1, 2)
    b = Vec(3, 4)
    s = 0
    for i in range(n):
        s += a.dot(b)
        if i == n // 3:
            a = Vec(1.5, 2)
        if i == 2 * n // 3:
            b = Vec(True, 1)
    return s


def list_mutation(n):
    xs = [1, 2, 3]
    i = 0
    for x in xs:
        if len(xs) < n:
            xs.append(x + i)
        i += 1
    ys = list(range(20))
    k = 0
    while k < len(ys):
        if ys[k] % 3 == 0:
            ys.pop(k)
        else:
            k += 1
    return len(xs), sum_list(xs), ys


def str_build(n):
    s = ""
    t = ""
    for i in range(n):
        s += str(i % 10)
        if i % 100 == 0:
            t = t + s[-3:] + ","
    u = s
    s += "!"
    return len(s), len(u), t[:40], u[-5:], s[-5:]


def none_paths(n):
    last = None
    cnt = 0
    for i in range(n):
        if last is None:
            last = i
        elif last is not None and i % 5 == 0:
            cnt += last
            last = None
    return cnt, last


def bool_math(n):
    s = 0
    for i in range(n):
        s += (i % 2 == 0) + (i % 3 == 0) * 2
        s -= True
    return s


def float_int_compare(n):
    c = 0
    x = 0.0
    for i in range(n):
        x += 0.1
        if x > i * 0.1 - 1e-9:
            c += 1
        if i == 7.0:
            c += 100
    return c, round(x, 6)


def dict_counts(words):
    d = {}
    for w in words:
        d[w] = d.get(w, 0) + 1
    keys = sorted(d.keys())
    return [[k, d[k]] for k in keys]


def tuple_unpack(n):
    a, b = 0, 1
    for i in range(n):
        a, b = b, (a + b) % 1000003
    return a, b


def deep_recursion(n):
    if n == 0:
        return 0
    return 1 + deep_recursion(n - 1)


def shapes_changing(n):
    shapes = [Rect(1, 2), Circle(1), Tri(2, 3)]
    t = 0
    for i in range(n):
        t += total_area(shapes)
        if i == n // 2:
            shapes.append(Rect(0.5, 0.5))
            shapes[0] = shapes[0].scale(2)
    return round(t, 6)


def stack_args(a, b, c, d, e, f, g, h):
    return a - b + c - d + e - f + g - h


def many_args(n):
    s = 0
    for i in range(n):
        s += stack_args(i, 1, 2, 3, 4, 5, 6, i % 4)
    return s


def kwargs_calls(n):
    def f(a, b=2, c=3):
        return a * 100 + b * 10 + c
    s = 0
    for i in range(n):
        if i % 3 == 0:
            s += f(1)
        elif i % 3 == 1:
            s += f(1, c=i % 10)
        else:
            s += f(a=2, b=i % 5)
    return s


def main():
    n = 3000
    print("sum_list", sum_list(list(range(100))), sum_list([0.5] * 10), sum_list([1, 2.5, True]))
    print("accumulate", accumulate(n, 3), accumulate(n, 0.25), accumulate(5, "ab"))
    print("mixed", mixed_loop(400))
    shapes = [Rect(2, 3), Circle(2), Tri(4, 5), Shape("s")]
    print("areas", total_area(shapes), total_area(shapes[:2]), total_area([Rect(1.5, 2)]))
    print("div", div_loop(n))
    print("raise", list(raise_in_hot(n)))
    print("index", list(index_errors([1, 2, 3, 4, 5], n)))
    print("attr", list(attr_errors([Circle(1), Rect(1, 1), Circle(2.5), Shape("x")] * 50)))
    print("gen", gen_consumer(n))
    print("closures", list(closures(n)))
    print("fib", fib(20))
    print("ack", ackermann(2, 3), ackermann(2, 50))
    print("primes", break_else(200)[-5:], len(break_else(400)))
    print("nested", nested_continue(n))
    print("global", use_global(1000))
    rebind_global()
    print("global2", use_global(1000))
    print("vec", vec_walk(n))
    print("pdot", poly_dot(n))
    print("listmut", list(list_mutation(50)))
    print("str", list(str_build(n)))
    print("none", list(none_paths(n)))
    print("bool", bool_math(n))
    print("fcmp", list(float_int_compare(n)))
    print("dict", dict_counts(("the cat sat on the mat the end " * 40).split()))
    print("unpack", list(tuple_unpack(n)))
    print("deep", deep_recursion(400))
    print("shapes", shapes_changing(1000))
    print("args", many_args(n))
    print("kwargs", kwargs_calls(n))
    # second round: everything warm, different types
    print("sum_list2", sum_list([1.5, 2.5]), sum_list(list(range(10))))
    print("accumulate2", accumulate(10, 7), accumulate(3, "z"))
    print("areas2", total_area([Circle(0.5), Tri(1, 1)]))
    print("vec2", vec_walk(11))


main()
