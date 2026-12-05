# J23 bug 40: an argument error raised while a call is being set up inside a `try`
# ended the script with exit 1 and no message, without reaching the `except`.
import subprocess

def f(a, b=1): return a

class P:
    def __init__(self, a=1): self.a = a
    def m(self, a, b=2): return a

class Q:
    def m(self, x=3): return x

class B:
    def m(self, a=1): return a

class C(B):
    def m(self):
        opts = {"zz": 2}
        try:
            return super().m(**opts)
        except TypeError as e:
            return str(e)

caught = []

def run(call):
    try:
        call()
        caught.append("no error")
    except TypeError as e:
        caught.append(str(e))

def plain_call():
    g = f
    g(1, zz=2)

def spread_call(): f(**{"a": 1, "zz": 2})

def ctor_call():
    k = P
    k(zz=1)

def method_unknown(o): o.m(zz=1)
def method_missing(o): o.m(b=1)
def method_twice(o): o.m(1, a=2)

run(plain_call)
run(spread_call)
run(ctor_call)
run(lambda: method_unknown(Q()))
run(lambda: method_missing(P()))
run(lambda: method_twice(P()))
assert len(caught) == 6
assert "unexpected keyword argument 'zz'" in caught[0], caught[0]
assert "unexpected keyword argument 'zz'" in caught[1], caught[1]
assert "unexpected keyword argument 'zz'" in caught[2], caught[2]
assert "unexpected keyword argument 'zz'" in caught[3], caught[3]
assert "missing 1 required positional argument: 'a'" in caught[4], caught[4]
assert "multiple values for argument 'a'" in caught[5], caught[5]
assert "unexpected keyword argument 'zz'" in C().m()

# the handler in the same function as the failing call
def here(o):
    try:
        o.m(zz=1)
    except TypeError:
        return "here"
assert here(Q()) == "here"

# writing a read-only native property
p = subprocess.Popen(["true"], stdout=subprocess.PIPE)
got = None
try:
    p.stdout.closed = 1
except Exception as e:     # AttributeError in CPython, RuntimeError in zen (bugs.md 49)
    got = str(e)
p.wait()
assert got is not None and ("read-only" in got or "not writable" in got), got

# the script goes on after all of them
total = 0
for i in range(3):
    try:
        method_unknown(Q())
    except TypeError:
        total += 1
assert total == 3
print("OK")
