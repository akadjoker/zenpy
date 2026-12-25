# fractions, the locks of threading, and math over objects. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


from fractions import Fraction as F
import math
import threading
import threading


def t(f):
    try:
        out(f())
    except Exception as e:
        out(type(e).__name__, e)


a = F(3, 4)
b = F(-5, 6)
for g in (lambda: F(), lambda: F(6,-4), lambda: F("3/6"), lambda: F(" -1.25 "), lambda: F("1e3"), lambda: F("2.5e-2"), lambda: F("-.5"), lambda: F("abc"), lambda: F("1/0"), lambda: F(1,0), lambda: F(0.1), lambda: F(2.5), lambda: F(a), lambda: F(a,b),
  lambda: a+b, lambda: a-b, lambda: a*b, lambda: a/b, lambda: a//b, lambda: a%b, lambda: b%a, lambda: divmod(a,b), lambda: a**2, lambda: a**-3, lambda: b**0, lambda: a**0.5, lambda: 2**F(3), lambda: 2**F(1,2), lambda: F(4)**F(1,2),
  lambda: 1+a, lambda: 1-a, lambda: 2*a, lambda: 1/a, lambda: 5//a, lambda: 5%a, lambda: a+0.5, lambda: 0.5-a, lambda: 1.0/a, lambda: a/2, lambda: a/0, lambda: a/0.0, lambda: -a, lambda: abs(b),
  lambda: a==0.75, lambda: a==F(6,8), lambda: a!=b, lambda: a>b, lambda: a<1, lambda: a<=0.75, lambda: F(4)==4, lambda: a=="x", lambda: a<"x", lambda: 3>a, lambda: sorted([a,b,F(1,3),0.1,2]),
  lambda: float(a), lambda: int(b), lambda: round(F(5,2)), lambda: round(F(7,2)), lambda: round(F(-5,2)), lambda: round(F(22,7),2), lambda: round(F(12345),-2), lambda: sum([a,b,1]), lambda: [a,b], lambda: str(a), lambda: f"{a} {a:.3f}",
  lambda: {a:1}[F(3,4)], lambda: {F(2):1}[2], lambda: bool(F(0)), lambda: F(3.141592653589793).limit_denominator(1000), lambda: F(math.pi).limit_denominator(10), lambda: a.as_integer_ratio(), lambda: F(None), lambda: F(1.5,2), lambda: max(a,b), lambda: F(3)*1.5, lambda: F(True)):
    t(g)
x = F(1)
for i in range(1, 15):
    x += F(1, i)
out(x, x.numerator, x.denominator)


class Point:        # math calls __float__ and the rounding methods
    def __float__(self):
        return 6.25

    def __floor__(self):
        return "down"


out(math.sqrt(Point()), math.floor(Point()), math.ceil(Point()), math.hypot(3, F(4)), math.atan2(Point(), 1.0) > 1)
lock = threading.Lock()
with lock:
    out(lock.locked(), lock.acquire(blocking=False))
out(lock.locked(), lock.acquire(), lock.locked())
lock.release()
t(lock.release)
again = threading.RLock()
with again:
    with again:
        out("inside")
t(again.release)
event = threading.Event()
out(event.is_set(), event.wait(0))
event.set()
out(event.wait(), threading.current_thread().name)

EXPECTED = r"""
0
-3/2
1/2
-5/4
1000
1/40
-1/2
ValueError Invalid literal for Fraction: 'abc'
ZeroDivisionError Fraction(1, 0)
ZeroDivisionError Fraction(1, 0)
3602879701896397/36028797018963968
5/2
3/4
-9/10
-1/12
19/12
-5/8
-9/10
-1
-1/12
2/3
(-1, Fraction(-1, 12))
9/16
64/27
1
0.8660254037844386
8
1.4142135623730951
2.0
7/4
1/4
3/2
4/3
6
1/2
1.25
-0.25
1.3333333333333333
3/8
ZeroDivisionError Fraction(1, 0)
ZeroDivisionError float division by zero
-3/4
5/6
True
True
True
True
True
True
True
False
TypeError '<' not supported between instances of 'Fraction' and 'str'
True
[Fraction(-5, 6), 0.1, Fraction(1, 3), Fraction(3, 4), 2]
0.75
0
2
4
-2
157/50
12300
11/12
[Fraction(3, 4), Fraction(-5, 6)]
3/4
3/4 0.750
1
1
False
355/113
22/7
(3, 4)
TypeError argument should be a string or a Rational instance
TypeError both arguments should be Rational instances
3/4
4.5
1
1532093/360360 1532093 360360
2.5 down 7 5.0 True
True False
False True True
RuntimeError release unlocked lock
inside
RuntimeError cannot release un-acquired lock
False False
True MainThread
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
