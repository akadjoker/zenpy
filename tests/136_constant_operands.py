def check(got, want):
    if got != want or type(got) != type(want):
        raise AssertionError("got " + repr(got) + " want " + repr(want))

def outcome(fn, x):
    try:
        v = fn(x)
        return repr(v)
    except TypeError:
        return "TypeError"

class D:
    def __init__(self, n):
        self.n = n
    def __add__(self, o):
        return "add " + str(o)
    def __radd__(self, o):
        return "radd " + str(o)
    def __sub__(self, o):
        return "sub " + str(o)
    def __rsub__(self, o):
        return "rsub " + str(o)
    def __mul__(self, o):
        return "mul " + str(o)
    def __rmul__(self, o):
        return "rmul " + str(o)
    def __mod__(self, o):
        return "mod " + str(o)
    def __floordiv__(self, o):
        return "floordiv " + str(o)
    def __truediv__(self, o):
        return "truediv " + str(o)
def f0(x):
    return x + 200
def f1(x):
    return x - 200
def f2(x):
    return 200 + x
def f3(x):
    return 200 - x
def f4(x):
    return x + -200
def f5(x):
    return x - -200
def f6(x):
    return -200 + x
def f7(x):
    return -200 - x
def f8(x):
    return x + 100000
def f9(x):
    return x - 100000
def f10(x):
    return 100000 + x
def f11(x):
    return 100000 - x
def f12(x):
    return x + 2.5
def f13(x):
    return x - 2.5
def f14(x):
    return 2.5 + x
def f15(x):
    return 2.5 - x
def f16(x):
    return x + -0.25
def f17(x):
    return x - -0.25
def f18(x):
    return -0.25 + x
def f19(x):
    return -0.25 - x
def f20(x):
    return 3 + x
def f21(x):
    return 3 - x
def f22(x):
    return -3 + x
def f23(x):
    return -3 - x
def f24(x):
    return 0 + x
def f25(x):
    return 0 - x
def f26(x):
    return 127 + x
def f27(x):
    return 127 - x
def f28(x):
    return -128 + x
def f29(x):
    return -128 - x
def f30(x):
    return x * 7
def f31(x):
    return 7 * x
def f32(x):
    return x * -3
def f33(x):
    return -3 * x
def f34(x):
    return x * 0
def f35(x):
    return 0 * x
def f36(x):
    return x * 1000
def f37(x):
    return 1000 * x
def f38(x):
    return x * 2.5
def f39(x):
    return 2.5 * x
def f40(x):
    return x * 100000
def f41(x):
    return 100000 * x
def f42(x):
    return x % 3
def f43(x):
    return x // 3
def f44(x):
    return x / 3
def f45(x):
    return x % -7
def f46(x):
    return x // -7
def f47(x):
    return x / -7
def f48(x):
    return x % 1000
def f49(x):
    return x // 1000
def f50(x):
    return x / 1000
def f51(x):
    return x % -1000
def f52(x):
    return x // -1000
def f53(x):
    return x / -1000
def f54(x):
    return x % 2.5
def f55(x):
    return x // 2.5
def f56(x):
    return x / 2.5
def f57(x):
    return x % -0.5
def f58(x):
    return x // -0.5
def f59(x):
    return x / -0.5
def f60(x):
    return x % 100000
def f61(x):
    return x // 100000
def f62(x):
    return x / 100000
def f63(x):
    return x % 0
def f64(x):
    return x // 0
def f65(x):
    return x / 0
def f66(x):
    return x % -1
def f67(x):
    return x // -1
def f68(x):
    return x % 0.0
def f69(x):
    return (x if x else 5) * 3
def f70(x):
    return 5 * (x if x else 7)
def f71(x):
    return 3 * 4 - x
def f72(x):
    return x * 2 + 1000 * x
def f73(x):
    return (x or 4) - 1000
def f74(x):
    return 7 - (x and 9)
def a0(x):
    v = x
    v += 3
    return v
g0 = 0
def b0(x):
    global g0
    g0 = x
    g0 += 3
    return g0
class H0:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v += 3
        return self.v
def c0(x):
    return H0(x).go()
def d0(x):
    h = H0(x)
    h.v += 3
    return h.v
def e0(x):
    xs = [x]
    xs[0] += 3
    return xs[0]
def a1(x):
    v = x
    v += 1000
    return v
g1 = 0
def b1(x):
    global g1
    g1 = x
    g1 += 1000
    return g1
class H1:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v += 1000
        return self.v
def c1(x):
    return H1(x).go()
def d1(x):
    h = H1(x)
    h.v += 1000
    return h.v
def e1(x):
    xs = [x]
    xs[0] += 1000
    return xs[0]
def a2(x):
    v = x
    v += 2.5
    return v
g2 = 0
def b2(x):
    global g2
    g2 = x
    g2 += 2.5
    return g2
class H2:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v += 2.5
        return self.v
def c2(x):
    return H2(x).go()
def d2(x):
    h = H2(x)
    h.v += 2.5
    return h.v
def e2(x):
    xs = [x]
    xs[0] += 2.5
    return xs[0]
def a3(x):
    v = x
    v -= 3
    return v
g3 = 0
def b3(x):
    global g3
    g3 = x
    g3 -= 3
    return g3
class H3:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v -= 3
        return self.v
def c3(x):
    return H3(x).go()
def d3(x):
    h = H3(x)
    h.v -= 3
    return h.v
def e3(x):
    xs = [x]
    xs[0] -= 3
    return xs[0]
def a4(x):
    v = x
    v -= 1000
    return v
g4 = 0
def b4(x):
    global g4
    g4 = x
    g4 -= 1000
    return g4
class H4:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v -= 1000
        return self.v
def c4(x):
    return H4(x).go()
def d4(x):
    h = H4(x)
    h.v -= 1000
    return h.v
def e4(x):
    xs = [x]
    xs[0] -= 1000
    return xs[0]
def a5(x):
    v = x
    v -= 2.5
    return v
g5 = 0
def b5(x):
    global g5
    g5 = x
    g5 -= 2.5
    return g5
class H5:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v -= 2.5
        return self.v
def c5(x):
    return H5(x).go()
def d5(x):
    h = H5(x)
    h.v -= 2.5
    return h.v
def e5(x):
    xs = [x]
    xs[0] -= 2.5
    return xs[0]
def a6(x):
    v = x
    v *= 3
    return v
g6 = 0
def b6(x):
    global g6
    g6 = x
    g6 *= 3
    return g6
class H6:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v *= 3
        return self.v
def c6(x):
    return H6(x).go()
def d6(x):
    h = H6(x)
    h.v *= 3
    return h.v
def e6(x):
    xs = [x]
    xs[0] *= 3
    return xs[0]
def a7(x):
    v = x
    v *= 1000
    return v
g7 = 0
def b7(x):
    global g7
    g7 = x
    g7 *= 1000
    return g7
class H7:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v *= 1000
        return self.v
def c7(x):
    return H7(x).go()
def d7(x):
    h = H7(x)
    h.v *= 1000
    return h.v
def e7(x):
    xs = [x]
    xs[0] *= 1000
    return xs[0]
def a8(x):
    v = x
    v *= 2.5
    return v
g8 = 0
def b8(x):
    global g8
    g8 = x
    g8 *= 2.5
    return g8
class H8:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v *= 2.5
        return self.v
def c8(x):
    return H8(x).go()
def d8(x):
    h = H8(x)
    h.v *= 2.5
    return h.v
def e8(x):
    xs = [x]
    xs[0] *= 2.5
    return xs[0]
def a9(x):
    v = x
    v %= 3
    return v
g9 = 0
def b9(x):
    global g9
    g9 = x
    g9 %= 3
    return g9
class H9:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v %= 3
        return self.v
def c9(x):
    return H9(x).go()
def d9(x):
    h = H9(x)
    h.v %= 3
    return h.v
def e9(x):
    xs = [x]
    xs[0] %= 3
    return xs[0]
def a10(x):
    v = x
    v %= 1000
    return v
g10 = 0
def b10(x):
    global g10
    g10 = x
    g10 %= 1000
    return g10
class H10:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v %= 1000
        return self.v
def c10(x):
    return H10(x).go()
def d10(x):
    h = H10(x)
    h.v %= 1000
    return h.v
def e10(x):
    xs = [x]
    xs[0] %= 1000
    return xs[0]
def a11(x):
    v = x
    v %= 2.5
    return v
g11 = 0
def b11(x):
    global g11
    g11 = x
    g11 %= 2.5
    return g11
class H11:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v %= 2.5
        return self.v
def c11(x):
    return H11(x).go()
def d11(x):
    h = H11(x)
    h.v %= 2.5
    return h.v
def e11(x):
    xs = [x]
    xs[0] %= 2.5
    return xs[0]
def a12(x):
    v = x
    v //= 3
    return v
g12 = 0
def b12(x):
    global g12
    g12 = x
    g12 //= 3
    return g12
class H12:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v //= 3
        return self.v
def c12(x):
    return H12(x).go()
def d12(x):
    h = H12(x)
    h.v //= 3
    return h.v
def e12(x):
    xs = [x]
    xs[0] //= 3
    return xs[0]
def a13(x):
    v = x
    v //= 1000
    return v
g13 = 0
def b13(x):
    global g13
    g13 = x
    g13 //= 1000
    return g13
class H13:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v //= 1000
        return self.v
def c13(x):
    return H13(x).go()
def d13(x):
    h = H13(x)
    h.v //= 1000
    return h.v
def e13(x):
    xs = [x]
    xs[0] //= 1000
    return xs[0]
def a14(x):
    v = x
    v //= 2.5
    return v
g14 = 0
def b14(x):
    global g14
    g14 = x
    g14 //= 2.5
    return g14
class H14:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v //= 2.5
        return self.v
def c14(x):
    return H14(x).go()
def d14(x):
    h = H14(x)
    h.v //= 2.5
    return h.v
def e14(x):
    xs = [x]
    xs[0] //= 2.5
    return xs[0]
def a15(x):
    v = x
    v /= 3
    return v
g15 = 0
def b15(x):
    global g15
    g15 = x
    g15 /= 3
    return g15
class H15:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v /= 3
        return self.v
def c15(x):
    return H15(x).go()
def d15(x):
    h = H15(x)
    h.v /= 3
    return h.v
def e15(x):
    xs = [x]
    xs[0] /= 3
    return xs[0]
def a16(x):
    v = x
    v /= 1000
    return v
g16 = 0
def b16(x):
    global g16
    g16 = x
    g16 /= 1000
    return g16
class H16:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v /= 1000
        return self.v
def c16(x):
    return H16(x).go()
def d16(x):
    h = H16(x)
    h.v /= 1000
    return h.v
def e16(x):
    xs = [x]
    xs[0] /= 1000
    return xs[0]
def a17(x):
    v = x
    v /= 2.5
    return v
g17 = 0
def b17(x):
    global g17
    g17 = x
    g17 /= 2.5
    return g17
class H17:
    def __init__(self, x):
        self.v = x
    def go(self):
        self.v /= 2.5
        return self.v
def c17(x):
    return H17(x).go()
def d17(x):
    h = H17(x)
    h.v /= 2.5
    return h.v
def e17(x):
    xs = [x]
    xs[0] /= 2.5
    return xs[0]
fns = [f0, f1, f2, f3, f4, f5, f6, f7, f8, f9, f10, f11, f12, f13, f14, f15, f16, f17, f18, f19, f20, f21, f22, f23, f24, f25, f26, f27, f28, f29, f30, f31, f32, f33, f34, f35, f36, f37, f38, f39, f40, f41, f42, f43, f44, f45, f46, f47, f48, f49, f50, f51, f52, f53, f54, f55, f56, f57, f58, f59, f60, f61, f62, f63, f64, f65, f66, f67, f68, f69, f70, f71, f72, f73, f74, a0, b0, c0, d0, e0, a1, b1, c1, d1, e1, a2, b2, c2, d2, e2, a3, b3, c3, d3, e3, a4, b4, c4, d4, e4, a5, b5, c5, d5, e5, a6, b6, c6, d6, e6, a7, b7, c7, d7, e7, a8, b8, c8, d8, e8, a9, b9, c9, d9, e9, a10, b10, c10, d10, e10, a11, b11, c11, d11, e11, a12, b12, c12, d12, e12, a13, b13, c13, d13, e13, a14, b14, c14, d14, e14, a15, b15, c15, d15, e15, a16, b16, c16, d16, e16, a17, b17, c17, d17, e17]
inputs = [0, 1, -1, 7, -7, 12345678, -12345678, 2.5, -2.5, 0.0, 1000000000000]
results = []
for i in range(len(fns)):
    row = []
    for x in inputs:
        try:
            row.append(outcome(fns[i], x))
        except ZeroDivisionError:
            row.append("ZeroDivisionError")
    results.append(" ".join(row))

def digest(rows):
    total = 0
    for row in rows:
        for ch in row:
            total = (total * 131 + ord(ch)) % 1000000007
    return total

others = []
for i in range(len(fns)):
    row = []
    for x in [None, [1], {1: 2}]:
        try:
            row.append(outcome(fns[i], x))
        except ZeroDivisionError:
            row.append("ZeroDivisionError")
    others.append(" ".join(row))
objects = []
for i in range(len(fns)):
    try:
        objects.append(outcome(fns[i], D(4)))
    except ZeroDivisionError:
        objects.append("ZeroDivisionError")

def text(x):
    return [x * 3, 3 * x, x * 0]
check(text("ab"), ["ababab", "ababab", ""])
check(text([1, 2]), [[1, 2, 1, 2, 1, 2], [1, 2, 1, 2, 1, 2], []])
def fmt(s):
    return s % 5
check(fmt("n=%d"), "n=5")
def big(x):
    return [x * 1000000, x + 3000000000, x - 3000000000, x % 1000003, x // 1000003]
check(big(4000000007), [4000000007000000, 7000000007, 1000000007, 4000000007 % 1000003, 4000000007 // 1000003])
def flag(x):
    return [x * 3, x + 1000, x % 3, x // 3, x / 2]
check(flag(True), [3, 1001, 1, 0, 0.5])
def lst(x):
    v = [0]
    v += x
    return v
check(lst([5]), [0, 5])
def chain(x):
    y = x = x * 3
    z = x % 7 + x // 7
    return (x, y, z)
c = chain(100)
check([c[0], c[1], c[2]], [300, 300, 48])
check(digest(results), 862315637)
check(digest(others), 503233632)
check(digest(objects), 26500668)
def zeros(a, b):
    d = divmod(a, b)
    return str(a % b) + " " + str(d[1])
check([zeros(0.0, -3.0), zeros(-2.5, 2.5), zeros(6.0, 3), zeros(-6, -3.0)], ["-0.0 -0.0", "0.0 0.0", "0.0 0.0", "-0.0 -0.0"])
if False:
    for i in range(len(results)):
        print(i, results[i])
print("ok")
