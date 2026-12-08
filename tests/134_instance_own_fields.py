def check(got, want):
    if got != want:
        raise AssertionError("got " + repr(got) + " want " + repr(want))

def missing(fn):
    try:
        fn()
    except AttributeError:
        return True
    return False

class C:
    kind = "c"
    def __init__(self):
        self.a = 1
    def hello(self):
        return "hello"

old = C()
x = C()
x.z = 5
setattr(x, "w" + str(1), 6)
new = C()
for other in [old, new]:
    check(hasattr(other, "z"), False)
    check(getattr(other, "z", "x"), "x")
    check(getattr(other, "w1", "y"), "y")
    check(missing(lambda: other.z), True)
    check(missing(lambda: getattr(other, "z")), True)
    check(("z" in dir(other), "w1" in dir(other), "a" in dir(other), "kind" in dir(other)), (False, False, True, True))
check((x.z, x.w1, x.a, hasattr(x, "z"), "z" in dir(x), "w1" in dir(x)), (5, 6, 1, True, True, True))
check(missing(lambda: C.z), True)

def read(o):
    return o.z
check(read(x), 5)
check(missing(lambda: read(new)), True)

def bump():
    new.z += 1
check(missing(bump), True)
new.z = 100
bump()
check((new.z, x.z, hasattr(old, "z")), (101, 5, False))

y = C()
y.q = 1
x.r = 2
check((hasattr(y, "r"), hasattr(x, "q"), y.q, x.r), (False, False, 1, 2))
check(missing(lambda: "{0.q}".format(x)), True)
check("{0.q}".format(y), "1")

def hide():
    x.hello = 3
check(missing(hide), True)  # zenpy: an instance attribute cannot hide a method (bugs 151)
check((x.hello(), new.hello(), old.hello()), ("hello", "hello", "hello"))
check(missing(lambda: x.nothing()), True)

check(missing(lambda: setattr(C, "z", "shared")), True)  # zenpy: a class variable is not written through its class
check((x.z, new.z), (5, 101))

class D(C):
    pass
d = D()
check((hasattr(d, "w1"), d.a, d.kind), (False, 1, "c"))

check(delattr(x, "w1"), None)
check((hasattr(x, "w1"), "w1" in dir(x)), (False, False))
check(missing(lambda: x.w1), True)
check(missing(lambda: delattr(x, "w1")), True)
check(missing(lambda: delattr(old, "r")), True)
check(missing(lambda: delattr(old, "never_written_" + str(1))), True)
x.w1 = 9
check(x.w1, 9)
check(missing(lambda: delattr(x, "hello")), True)
check(x.hello(), "hello")
delattr(new, "z")
check(missing(lambda: new.z), True)

class E:
    def __init__(self):
        self.a = 1

e = E()
e.dyn = 2
e.dyn2 = 3

def make():
    class F(E):
        def __init__(self):
            self.a = 4
            self.q = 5
    return F

f = make()()
check((f.a, f.q, hasattr(f, "dyn"), hasattr(f, "dyn2"), e.dyn, e.dyn2), (4, 5, False, False, 2, 3))
check(missing(lambda: delattr(f, "dyn")), True)
f.dyn = 6
delattr(f, "dyn")
check((hasattr(f, "dyn"), f.q), (False, 5))

many = [C() for i in range(2000)]
for i in range(0, 2000, 3):
    setattr(many[i], "f" + str(i % 7), [i])
check(sum(1 for m in many if hasattr(m, "f3")), sum(1 for i in range(0, 2000, 3) if i % 7 == 3))
print("ok")
