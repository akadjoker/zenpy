# J40: `//` (IDIV, IDIVI), `raise` and `is None` / `is not None` jumps inside compiled loops: same values as the
# interpreter. Run with ZEN_JIT_THRESHOLD=1 and the default. Values from CPython.
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

def idiv_regs(n):
    s = 0
    for i in range(n):
        a = i * 37 - 50000
        b = (i % 13) - 6
        if b == 0:
            b = 7
        s += a // b
    return s
check(idiv_regs(5000), 2315152)

def idiv_consts(n):
    s = 0
    for i in range(n):
        x = i * 31 - 70000
        s += x // 2 + x // 8 + x // 3 + x // 7 + x // -3 + x // 64 + x // 100
    return s
check(idiv_consts(5000), 29680237)

def idiv_zero(n):
    bad = 0
    s = 0
    for i in range(n):
        try:
            s += 1000 // (i % 5)
        except ZeroDivisionError:
            bad += 1
    return [s, bad]
check(idiv_zero(3000), [1249800, 600])

def idiv_minus_one(n):
    s = 0
    for i in range(n):
        d = -1 if i % 2 else 3
        s += (i * 11) // d
    return s
check(idiv_minus_one(3000), -16506000)

def idiv_float(n):
    s = 0.0
    for i in range(n):
        x = i * 1.5 - 300
        s += x // 4
        if i == n // 2:
            s += 7 // 2.0
    return s
check(idiv_float(2000), 598753.0)

class E(Exception):
    pass

def raise_loop(n):
    caught = 0
    s = 0
    i = 0
    while i < n:
        i += 1
        try:
            if i % 7 == 0:
                raise E("e")
            s += i
        except E:
            caught += 1
    return [s, caught]
check(raise_loop(5000), [10715715, 714])

def raise_out(n):
    s = 0
    for i in range(n):
        if i == n - 1:
            raise ValueError("last %d" % i)
        s += i
    return s
try:
    raise_out(3000)
except ValueError as e:
    check(str(e), "last 2999")

def isnone(n):
    xs = [None if i % 3 == 0 else i for i in range(n)]
    a = 0
    b = 0
    for x in xs:
        if x is None:
            a += 1
        if x is not None:
            b += x
    return [a, b]
check(isnone(3000), [1000, 3000000])
def shl(n):
    s = 0
    for i in range(n):
        s = (s + ((i % 1000) << (i % 40)) + (1 << (i % 63))) % 1000000007
    return s
check(shl(3000), 880943655)

def shl_errors(n):
    bad = 0
    s = 0
    for i in range(n):
        try:
            s = (s + (i % 2 << 62) % 1000003 + (0 << (i % 100)) + (3 << (i % 5 - 1))) % 1000003
        except OverflowError:
            bad += 1
        except ValueError:
            bad += 1000
    return [s % 1000003, bad]
check(shl_errors(3000), [232785, 600000])
def pops(n):
    st = []
    s = 0
    errs = 0
    for i in range(n):
        st.append(i)
        st.append(i * 2)
        if i % 3 == 0:
            s += st.pop(-2)
        elif i % 3 == 1:
            s += st.pop(0)
        s += st.pop()
        try:
            if i % 11 == 0:
                s += st.pop(99999)
            if i % 13 == 0:
                [].pop()
        except IndexError:
            errs += 1
    return [s, errs, len(st), st[:5]]
check(pops(3000), [11245500, 483, 1000, [1501, 1502, 1504, 1505, 1507]])
print("ok")
