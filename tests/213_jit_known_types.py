# J40 item 4: the JIT keeps what it knows of each register's type across the loop (checks at its entry, facts
# carried through jumps). Every case here changes a type where the compiled code could assume the old one.


def int_then_float(n):
    # s is an int for most of the loop, then a float: the loop's code assumed an int at its start
    s = 0
    for i in range(n):
        if i == 700:
            s = s + 0.5
        s = s + i
    return s


def branch_types(n):
    # x is an int on one side and a float on the other: not known after the join
    t = 0.0
    for i in range(n):
        if i % 3 == 0:
            x = i
        else:
            x = i * 0.25
        t = t + x * 2
    return t


def move_carries(n):
    # zr = t (a MOVE) carries the float type around the loop
    zr = 0.0
    zi = 0.0
    k = 0
    while k < n:
        t = zr * 0.5 - zi * 0.25 + 1.0
        zi = zr * zi + 0.125
        zr = t
        k += 1
    return zr + zi


def closure_changes(n):
    # a call may change any register through a closure: x stops being an int
    x = 1
    acc = 0.0

    def bump(i):
        nonlocal x
        if i == 600:
            x = 2.5

    for i in range(n):
        bump(i)
        acc = acc + x
    return acc


def poly(a, b):
    # called with ints, then floats, then ints again: the entry checks fail, then none are assumed
    s = a
    for i in range(20):
        s = s * b + i
    return s


def continue_types(n):
    # the continue path writes a float into v, the other an int
    tot = 0
    v = 0
    i = 0
    while i < n:
        i += 1
        if i % 5 == 0:
            v = 0.5
            continue
        v = i
        tot = tot + v
    return tot * 10 + v


def nested_outer_changes(n):
    # the inner loop turns the outer loop's acc into a float halfway
    acc = 0
    for j in range(n):
        for k in range(10):
            if j == n // 2 and k == 3:
                acc = acc * 1.0
            acc = acc + k
    return acc


def reentry(vals):
    # the same loop entered again and again with an int, then with a float, in r
    out = []
    for r in vals:
        q = r
        for i in range(50):
            q = q + r
        out.append(q)
    return out


def bool_and_int(n):
    # a flag that is a bool, then an int
    flag = False
    c = 0
    for i in range(n):
        if i == 400:
            flag = 3
        if flag:
            c += 1
    return c


def list_len_type(n):
    xs = []
    total = 0
    for i in range(n):
        xs.append(i)
        total = total + len(xs)
    return total


print(int_then_float(1500))
print(branch_types(1200))
print(move_carries(900))
print(closure_changes(1000))
print(poly(2, 3) % 1000003, poly(1.5, 0.5), poly(3, 2) % 1000003, poly(0.25, 1.25))
for k in range(30):
    poly(k, 2)
    poly(k * 0.5, 0.75)
print(poly(5, 3) % 1000003, poly(2.5, 1.5))
print(continue_types(1003))
print(nested_outer_changes(400))
r = reentry([1, 2, 3] * 300 + [1.5, 2.5] + [4, 5] * 300)
print(r[898:904], r[-3:])
print(bool_and_int(1000))
print(list_len_type(1500))
