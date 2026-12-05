# A local first assigned inside a loop body must not take a register that code earlier in the body uses as
# a temporary: the next iteration runs that code again. A def or const inside a block belongs to the whole
# function (or to the module), not to the block.

def for_range():
    for i in range(3):
        t = abs(-i - 100)
        if i == 0:
            x = 5
    assert x == 5, x
    assert t == 102, t

def while_loop():
    i = 0
    while i < 3:
        t = max(i, 2, 3, 4, 5)
        if i == 0:
            first = "keep"
        i += 1
    assert first == "keep", first

def for_list():
    out = []
    for v in [10, 20, 30]:
        out.append(str(v) + "!")
        if v == 10:
            first = v
    assert first == 10, first
    assert out == ["10!", "20!", "30!"], out

def unpack():
    for i in range(3):
        t = max(i, 2, 3, 4, 5)
        if i == 0:
            a, b = 1, 2
    assert a == 1 and b == 2

def annotated():
    for i in range(3):
        t = max(i, 2, 3, 4, 5)
        if i == 0:
            z: int = 9
    assert z == 9, z

def constant():
    for i in range(3):
        t = max(i, 2, 3, 4, 5)
        if i == 0:
            const C = 4
    assert C == 4, C

def nested_loops():
    for i in range(3):
        for j in range(3):
            t = max(i, j, 2, 3, 4)
            if i == 0 and j == 0:
                deep = "deep"
        u = min(i, 7, 8, 9)
        if i == 0:
            outer = "outer"
    assert deep == "deep", deep
    assert outer == "outer", outer

def try_in_loop():
    for i in range(3):
        try:
            if i == 1:
                raise IndexError()
            ok = i * 2
        except IndexError:
            bad = i * 3
        finally:
            fin = i
    assert ok == 4 and bad == 3 and fin == 2, [ok, bad, fin]

def def_in_if():
    y = 5
    if y:
        def get():
            return y
    assert get() == 5

def def_in_try_and_with():
    try:
        def a():
            return "a"
    except ValueError:
        pass
    assert a() == "a"

def def_in_loop():
    for i in range(3):
        t = abs(-i - 50)
        if i == 0:
            def g():
                return "g"
        assert g() == "g"
    assert g() == "g"

def def_twice(flag):
    if flag:
        def pick():
            return "yes"
    else:
        def pick():
            return "no"
    return pick()

def def_over_none(flag):
    cb = None
    if flag:
        def cb():
            return 1
    return cb

def recursive_in_block():
    if True:
        def fact(n):
            return 1 if n < 2 else n * fact(n - 1)
    assert fact(5) == 120

def default_in_loop():
    fs = []
    for i in range(3):
        def h(k=i * 10):
            return k
        fs.append(h)
    assert fs[0]() == 0 and fs[2]() == 20

for_range()
while_loop()
for_list()
unpack()
annotated()
constant()
nested_loops()
try_in_loop()
def_in_if()
def_in_try_and_with()
def_in_loop()
assert def_twice(True) == "yes"
assert def_twice(False) == "no"
assert def_over_none(False) is None
assert def_over_none(True)() == 1
recursive_in_block()
default_in_loop()

# at the top level of the file
if True:
    def top():
        return 1
assert top() == 1

for i in range(3):
    t = max(i, 2, 3, 4, 5)
    if i == 0:
        def top_in_loop():
            return "g"
    assert top_in_loop() == "g"
assert top_in_loop() == "g"

if True:
    const LIMIT = 7
assert LIMIT == 7

def make_global():
    global made
    if True:
        def made():
            return "made"

make_global()
assert made() == "made"

print("ok")
