# Bug 178: the fused field + arithmetic forms (self.f * k, self.f - k, self.p = self.p + self.v * dt) counted a None
# field as 0, where the plain operators give the TypeError. Bools stay numbers, as in Python.
class C:
    def __init__(self, s, v):
        self.s = s
        self.p = 1.0
        self.v = v

    def mul(self, k):
        return self.s * k

    def sub(self, k):
        return self.s - k

    def step(self, dt):
        self.p = self.p + self.v * dt


def run(label, f):
    try:
        print(label, "->", f())
    except TypeError:
        print(label, "TypeError")


n = C(None, None)
run("None mul", lambda: n.mul(2))
run("None sub", lambda: n.sub(2))
run("None muladd", lambda: n.step(0.5))
print("p after", n.p)
t = C(True, True)
run("bool mul", lambda: t.mul(3))
run("bool sub", lambda: t.sub(3))
t.step(0.5)
print("bool muladd", t.p)
f = C(2.5, 4)
run("float mul", lambda: f.mul(2))
f.step(0.25)
print("float muladd", f.p)
