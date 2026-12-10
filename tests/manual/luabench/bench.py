# Small kernels, same algorithm as bench.lua line by line. Each prints: name ms checksum
import time


def k_intloop(n):
    s = 0
    for i in range(n):
        s = (s + i * i) % 1000003
    return s


def k_mandel(size):
    count = 0
    for py in range(size):
        ci = py * 2.0 / size - 1.0
        for px in range(size):
            cr = px * 3.0 / size - 2.0
            zr = 0.0
            zi = 0.0
            it = 0
            while it < 50 and zr * zr + zi * zi < 4.0:
                t = zr * zr - zi * zi + cr
                zi = 2.0 * zr * zi + ci
                zr = t
                it += 1
            count += it
    return count


def k_dispatch(n):
    # tiny stack VM: the hot loop is a while with an if/elif chain
    code = [0, 1, 0, 2, 1, 3, 2, 0, 1, 4, 5]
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
            acc = (acc + x) % 1000003
        elif op == 2:
            x = x * 3 % 1009
        elif op == 3:
            acc ^= x
        elif op == 4:
            acc = acc - x if acc > x else acc + x
        else:
            pc = 0
        steps += 1
    return acc


class V3:
    def __init__(self, x, y, z):
        self.x = x
        self.y = y
        self.z = z

    def __add__(self, o):
        return V3(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o):
        return V3(self.x - o.x, self.y - o.y, self.z - o.z)

    def __mul__(self, k):
        return V3(self.x * k, self.y * k, self.z * k)

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z


def k_vec3(n):
    p = V3(0.0, 0.0, 0.0)
    v = V3(1.0, 0.5, 0.25)
    g = V3(0.0, -0.01, 0.0)
    e = 0.0
    for i in range(n):
        v = v + g
        p = p + v * 0.01
        if p.y < 0.0:
            v = V3(v.x, -v.y * 0.9, v.z)
        e += v.dot(v)
    return int(e)


def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)


def k_fib(n):
    return fib(n)


def k_sieve(n):
    total = 0
    for rep in range(3):
        flags = [True] * (n + 1)
        count = 0
        for i in range(2, n + 1):
            if flags[i]:
                count += 1
                j = i * i
                while j <= n:
                    flags[j] = False
                    j += i
        total += count
    return total


class Shape:
    def area(self):
        return 0.0


class Rect(Shape):
    def __init__(self, w, h):
        self.w = w
        self.h = h

    def area(self):
        return self.w * self.h


class Circle(Shape):
    def __init__(self, r):
        self.r = r

    def area(self):
        return 3.14159 * self.r * self.r


class Square(Rect):
    def __init__(self, s):
        Rect.__init__(self, s, s)


def k_poly(n):
    shapes = []
    for i in range(100):
        if i % 3 == 0:
            shapes.append(Rect(i % 7 + 1, 2))
        elif i % 3 == 1:
            shapes.append(Circle(i % 5 + 1))
        else:
            shapes.append(Square(i % 4 + 1))
    t = 0.0
    for r in range(n):
        for s in shapes:
            t += s.area()
    return int(t)


def k_strings(n):
    parts = []
    total = 0
    for i in range(n):
        s = "item" + str(i % 100)
        total += len(s)
        if i % 10 == 0:
            parts.append(s)
    joined = ",".join(parts)
    return total + len(joined)


def k_listops(n):
    xs = []
    for i in range(n):
        xs.append((i * 7919) % 10007)
    s = 0
    for rep in range(5):
        for i in range(len(xs)):
            xs[i] = (xs[i] * 3 + rep) % 10007
            s += xs[i]
    return s % 1000003


def run(name, f, arg):
    t0 = time.perf_counter()
    r = f(arg)
    ms = (time.perf_counter() - t0) * 1000.0
    print("%-9s %8.1f %d" % (name, ms, r))


run("intloop", k_intloop, 3000000)
run("mandel", k_mandel, 250)
run("dispatch", k_dispatch, 3000000)
run("vec3", k_vec3, 500000)
run("fib", k_fib, 27)
run("sieve", k_sieve, 1000000)
run("poly", k_poly, 20000)
run("strings", k_strings, 500000)
run("listops", k_listops, 300000)
