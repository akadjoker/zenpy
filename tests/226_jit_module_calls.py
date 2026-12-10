# Module natives called straight from compiled code (CALLMOD): the module register and its node checked on every
# call (the global `math` rebound to an object with the same methods goes the general way), errors raised in
# the native (math.factorial of a negative number), natives that return ints, floats and lists
import math

real_math = math


class FakeMath:
    def floor(self, x):
        return -1

    def fabs(self, x):
        return 1000.0

    def gcd(self, a, b):
        return 0


def set_math(m):
    global math
    math = m


def sums(n):
    t = 0.0
    k = 0
    for i in range(n):
        x = i * 0.01
        t += math.sin(x) + math.floor(x) + math.fabs(x - 5.0) + math.cos(x) * math.exp(-x)
        k += math.gcd(i, 12) + math.factorial(i % 6)
    return [round(t, 6), k]


def rebind(n):
    # math changes in the middle of the compiled loop (set_math runs in the interpreter), and back
    t = 0.0
    for i in range(n):
        if i == n // 3:
            set_math(FakeMath())
        if i == 2 * n // 3:
            set_math(real_math)
        t += math.floor(i * 0.5) + math.fabs(-i) + math.gcd(i, 6)
    return t


def three(n):
    t = 0.0
    for i in range(n):
        t += math.floor(i * 0.5) + math.fabs(-i) + math.gcd(i, 6)
    return t


def caught(n):
    # math.factorial raises for a negative number: caught in the loop
    bad = 0
    t = 0
    for i in range(n):
        try:
            t += math.factorial(i % 4 - 1)
        except ValueError:
            bad += 1
    return [t, bad]


def raises_out(n):
    t = 0
    for i in range(n):
        t += math.factorial(-1 if i == n - 3 else 5)
    return t


print(sums(3000))
print(rebind(3000))
print(three(3000))
set_math(FakeMath())
print(three(100))
set_math(real_math)
print(three(100))
print(sums(100))
print(caught(2000))
try:
    print(raises_out(500))
except ValueError as e:
    print("ValueError caught")
