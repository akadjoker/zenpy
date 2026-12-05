# / // ** % + - and unary minus on operands that are not numbers used to give a
# number (0.0, -0.0, ...) and go on: they raise TypeError, as in Python. The
# Python names __truediv__, __floordiv__ and __pow__ are looked up.

def div(a, b): return a / b
def idiv(a, b): return a // b
def power(a, b): return a ** b
def mod(a, b): return a % b
def neg(a, b): return -a
def add1(a, b): return a + 1
def sub1(a, b): return a - 1

def aug_div(a, b):
    a /= b
    return a

def aug_idiv(a, b):
    a //= b
    return a

def aug_pow(a, b):
    a **= b
    return a

def aug_mod(a, b):
    a %= b
    return a

def aug_add1(a, b):
    a += 1
    return a

def aug_sub1(a, b):
    a -= 1
    return a

def outcome(f, a, b):
    try:
        r = f(a, b)
    except TypeError as e:
        return "TypeError " + str(e)
    except ZeroDivisionError:
        return "ZeroDivisionError"
    return "value " + str(r)

class E:
    pass

def fn():
    pass

# CPython's message names the augmented operator ("/="), so those only print the class
def check(line, exact):
    assert line.startswith("TypeError "), line
    print(line if exact else line.split()[0])

plain = [div, idiv, power, mod]
augmented = [aug_div, aug_idiv, aug_pow, aug_mod]

bad = [None, [1], {"k": 1}, E()]
for x in bad:
    for f in plain:
        check(outcome(f, x, 2), True)
        check(outcome(f, 2, x), True)
    for f in augmented:
        check(outcome(f, x, 2), False)
        check(outcome(f, 2, x), False)
    for f in [div, idiv, mod]:
        assert outcome(f, x, 0).startswith("TypeError "), "zero divisor"

# a string on either side (a string on the left of % formats)
for pair in [["ab", 2], [2, "ab"], ["ab", "cd"]]:
    for f in [div, idiv, power]:
        check(outcome(f, pair[0], pair[1]), True)
    for f in [aug_div, aug_idiv, aug_pow]:
        check(outcome(f, pair[0], pair[1]), False)
print(outcome(mod, 2, "ab"))
print(outcome(power, 2, "3"))

# x + 1 and x - 1 with a literal: the error x + y and x - y give
for x in [None, [1], {"k": 1}, fn]:
    for f in [add1, sub1, aug_add1, aug_sub1]:
        assert outcome(f, x, 0).startswith("TypeError "), outcome(f, x, 0)
for x in ["10", E()]:
    check(outcome(sub1, x, 0), True)
    check(outcome(aug_sub1, x, 0), False)
print(outcome(sub1, None, 0))

class Holder:
    def __init__(self):
        self.v = [1]

def field():
    h = Holder()
    try:
        h.v -= 1
    except TypeError:
        return "TypeError"
    return "no error"

print(field())

# unary minus
for x in ["a", [1], None, {}, E()]:
    line = outcome(neg, x, 0)
    assert line.startswith("TypeError "), line
    print(line)
assert outcome(neg, fn, 0).startswith("TypeError ")

def negate(v):
    return -v

print(negate(True), negate(False), negate(True) + 1, negate(5), negate(-2.5), negate(0.0))
print(-True, -False)

# the numbers are as before
print(div(7, 2), div(True, 2), div(1.5, True), idiv(7, 2), idiv(-7, 2), idiv(7.5, 2), mod(7, 3), mod(-7, 3), mod(7.5, 2))
print(power(2, 10), power(2, -1), power(2.5, 2), power(0, 0), power(4, 0.5))
for f in [div, idiv, mod]:
    for a, b in [[1, 0], [1.0, 0], [1, 0.0], [True, False]]:
        assert outcome(f, a, b) == "ZeroDivisionError", outcome(f, a, b)
print(add1(1, 0), add1(True, 0), add1(1.5, 0), sub1(1, 0), sub1(False, 0), sub1(1.5, 0))

# the Python names of the operators
class N:
    def __init__(self, v):
        self.v = v
    def __truediv__(self, o):
        return "truediv " + str(self.v) + " " + str(o)
    def __floordiv__(self, o):
        return "floordiv " + str(self.v) + " " + str(o)
    def __pow__(self, o):
        return "pow " + str(self.v) + " " + str(o)
    def __mod__(self, o):
        return "mod " + str(self.v) + " " + str(o)

class Sub(N):
    pass

class Over(N):
    def __pow__(self, o):
        return "over " + str(o)

for v in [N(6), Sub(7), Over(8)]:
    print(v / 2, v // 2, v ** 2, v % 2)
    for f in [aug_div, aug_idiv, aug_pow, aug_mod]:
        print(f(v, 3))

# without the reflected method the other side is still an error
print(outcome(idiv, 2, N(1)))
print(outcome(power, 2, N(1)))

class Named:
    def __str__(self):
        return "named"

print("%s!" % Named())
print("%s and %d" % (Named(), 3))
print("ok")
