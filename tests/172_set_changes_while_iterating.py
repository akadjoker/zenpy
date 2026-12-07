# A set whose size changes inside its own `for` raises at the next step; `s &= t` and friends replace the
# node table under the walk and must never be read past its end.
def raises(f):
    try:
        f()
    except RuntimeError as e:
        return "set changed size" in str(e).lower()
    return False

def make(n):
    s = set()
    for i in range(n):
        s.add(i)
    return s

def op_and_empty():
    s = make(5)
    for x in s:
        s &= set()

def op_and_one():
    s = make(200)
    for x in s:
        s &= {x}

def op_sub():
    s = make(40)
    for x in s:
        s -= {x}

def op_xor():
    s = make(5)
    for x in s:
        s ^= {x + 100}

def op_or():
    s = make(3)
    for x in s:
        s |= {x + 100}

def op_remove():
    s = make(9)
    for x in s:
        s.remove(x)

def op_clear():
    s = make(9)
    for x in s:
        s.clear()

def op_add_one():
    s = make(3)
    for x in s:
        s.add(100)

def op_comprehension():
    s = make(9)
    return [s.discard(x) for x in s]

for f in (op_and_empty, op_and_one, op_sub, op_xor, op_or, op_remove, op_clear, op_add_one, op_comprehension):
    assert raises(f), f

# a change that leaves the size as it was goes through
s = make(4)
n = 0
for x in s:
    s |= {0}
    s &= make(4)
    n += 1
assert n == 4 and len(s) == 4

# the loop's last step: nothing left to walk, still an error
last = {7}
def op_last():
    for x in last:
        last.add(8)
assert raises(op_last)

# sets that are only read keep working, nested walks included
a = make(6)
total = 0
for x in a:
    for y in a:
        total += x + y
assert total == 180
print("ok")
