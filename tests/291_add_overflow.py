# int + int, int - int and -int past 64 bits are an OverflowError on every path. CPython has big integers: there the
# result is just larger, so the test asks for "raised or exact". Cut at once by % or &, the value is CPython's.
MAX = 9223372036854775807
MIN = -MAX - 1

def over(f):
    try:
        r = f()
    except OverflowError:
        return True
    return r > MAX or r < MIN

def add(a, b):
    return a + b
def sub(a, b):
    return a - b
def neg(a):
    return -a

assert add(MAX, 0) == MAX and add(MAX, MIN) == -1 and add(MIN, MAX) == -1 and add(MAX - 1, 1) == MAX
assert sub(MIN, 0) == MIN and sub(-1, MAX) == MIN and sub(MIN, MIN) == 0 and sub(-1, MIN) == MAX
assert neg(MAX) == -MAX and neg(-MAX) == MAX and neg(True) == -1 and neg(0) == 0
assert add(MAX, 1.0) == 9.223372036854775807e18 and add(True, True) == 2 and sub(MAX, True) == MAX - 1

assert over(lambda: add(MAX, 1)) and over(lambda: add(1, MAX)) and over(lambda: add(MIN, -1)) and over(lambda: add(MIN, MIN))
assert over(lambda: add(MAX, MAX)) and over(lambda: add(MAX, True))
assert over(lambda: sub(MIN, 1)) and over(lambda: sub(0, MIN)) and over(lambda: sub(MAX, -1)) and over(lambda: sub(MAX, MIN))
assert over(lambda: neg(MIN))

# constants: small, from the table, on the left
def constants(x):
    return [over(lambda: x + 1), over(lambda: x - -1), over(lambda: x + 100000), over(lambda: 100000 + x),
            over(lambda: x - 100000), over(lambda: -100000 - x), over(lambda: x - 1), over(lambda: 5 - x)]
assert constants(MAX) == [True, True, True, True, False, True, False, False]
assert constants(MIN) == [False, False, False, False, True, False, True, True]

# += and -= on a local, a global, a field, an item and a captured variable
g = MAX
class Box:
    n = 0
def local_add(x, k):
    x += k
    return x
def local_one(x):
    x += 1
    return x
def local_less(x):
    x -= 1
    return x
def global_one():
    global g
    g += 1
    return g
def field(k):
    b = Box()
    b.n = MAX
    b.n += k
    return b.n
def field_one():
    b = Box()
    b.n = MIN
    b.n -= 1
    return b.n
def item():
    xs = [MAX]
    xs[0] += 1
    return xs[0]
def captured():
    n = MAX
    def up():
        nonlocal n
        n += 1
        return n
    return up()
for f in (lambda: local_add(MAX, 1), lambda: local_add(MIN, -1), lambda: local_one(MAX), lambda: local_less(MIN), global_one,
          lambda: field(1), field_one, item, captured):
    assert over(f)

# field and arithmetic in one instruction, and the field keeps its value
class Body:
    def __init__(self, x, vx):
        self.x = x
        self.vx = vx
    def step(self, dt):
        self.x = self.x + self.vx * dt
        return self.x
    def far(self, k):
        return k - self.x
b = Body(MAX, 1)
assert over(lambda: b.step(1)) and over(lambda: Body(MIN, 0).far(0)) and Body(5, 2).far(6) == 1
b = Body(1.5, 2 ** 40)
assert b.step(2) == 2199023255553.5 and over(lambda: Body(1.5, 2 ** 40).step(2 ** 40))
assert Body(1, 2).step(3) == 7 and Body(1, 2).step(0.5) == 2.0 and Body(1, True).step(3) == 4

# a loop that ends at the edge
assert list(range(MAX - 2, MAX)) == [MAX - 2, MAX - 1] and list(range(MIN + 2, MIN, -1)) == [MIN + 2, MIN + 1]
seen = []
for i in range(MAX - 3, MAX, 2):
    seen.append(i)
assert seen == [MAX - 3, MAX - 1]
assert over(lambda: sum([MAX, 1])) and over(lambda: sum([MIN], -1)) and sum([MAX, -1, 1]) == MAX

# cut at once: the same as in CPython
def mix(h, x):
    return (h + x) & 0xFFFFFFFF
def turn(h, x):
    return (h - x) % 1000000007
def fold(h, x, m):
    h = (h * 31 + x) % m
    return h
def grow(h, x):
    h += x
    h &= 0xFFFFFFFF
    return h
assert mix(MAX, MAX) == 4294967294 and mix(MIN, -1) == 4294967295
assert turn(MIN, MAX) == 256290809 + 0 or turn(MIN, MAX) == (MIN % 1000000007 - MAX % 1000000007) % 1000000007
assert fold(MAX, MAX, 97) == (MAX % 97 * 31 + MAX % 97) % 97
assert grow(MAX, 10) == 9
assert (MAX + 1) % 10 == 8 and (MAX + 100000) // 100000 == 92233720368548 + 0 * MAX and (-3 - MAX) % 7 == ((-3) % 7 - MAX % 7) % 7
assert (MAX + 1) >> 1 == 4611686018427387904

# a bool is an int
assert (True // 1, 7 // True, True % 2, 7 % True, True ** 2) == (1, 7, 1, 0, 1)
assert repr([True // 2, 7 % True, True ** True, 5 // True]) == "[0, 0, 1, 5]"

def text(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
def aug(op, a, b):
    if op == "-": a -= b
    elif op == "*": a *= b
    elif op == "/": a /= b
    elif op == "//": a //= b
    elif op == "%": a %= b
    elif op == "**": a **= b
    return a
for op in ("-", "*", "/", "//", "%", "**"):
    assert text(lambda: aug(op, 1, None)) == "TypeError: unsupported operand type(s) for " + op + "=: 'int' and 'NoneType'", op
    assert text(lambda: aug(op, {}, 1.5)) == "TypeError: unsupported operand type(s) for " + op + "=: 'dict' and 'float'", op
assert text(lambda: 1 - "a") == "TypeError: unsupported operand type(s) for -: 'int' and 'str'"
assert text(lambda: [1] - 1) == "TypeError: unsupported operand type(s) for -: 'list' and 'int'"
assert text(lambda: None * 2) == "TypeError: unsupported operand type(s) for *: 'NoneType' and 'int'"
assert text(lambda: 2 ** None) == "TypeError: unsupported operand type(s) for ** or pow(): 'int' and 'NoneType'"
assert text(lambda: [1] + 1) == 'TypeError: can only concatenate list (not "int") to list'
assert text(lambda: {} + 1) == "TypeError: unsupported operand type(s) for +: 'dict' and 'int'"
assert text(lambda: None - 1) == "TypeError: unsupported operand type(s) for -: 'NoneType' and 'int'"
assert text(lambda: (1,) + 5) == 'TypeError: can only concatenate tuple (not "int") to tuple'
assert text(lambda: 0.0 ** -1) == 'ZeroDivisionError: 0.0 cannot be raised to a negative power'
assert text(lambda: 10.0 ** 400) == "OverflowError: (34, 'Numerical result out of range')"
assert text(lambda: 1 / 0) == 'ZeroDivisionError: division by zero'
assert text(lambda: 1.0 / 0) == 'ZeroDivisionError: float division by zero'
assert text(lambda: 1 // 0) == 'ZeroDivisionError: integer division or modulo by zero'
assert text(lambda: 1.0 // 0) == 'ZeroDivisionError: float floor division by zero'
assert text(lambda: 1 % 0) == 'ZeroDivisionError: integer modulo by zero'
assert text(lambda: True // 0) == 'ZeroDivisionError: integer division or modulo by zero'
assert text(lambda: True % False) == 'ZeroDivisionError: integer modulo by zero'
print("ok")
