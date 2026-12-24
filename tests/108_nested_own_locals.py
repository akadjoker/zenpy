# A name a nested function assigns itself (plain, tuple/unpack, augmented, for target,
# with-as, except-as, import) is that function's own local: the enclosing function, which
# only assigns the same name afterwards, is not told about it.
import os
nothing = "/dev/null" if os.path.exists("/dev/null") else "NUL"

def outer(t):
    def alpha(im):
        low, mid, high, most = 0, 0, 0, 0
        for a in im:
            low += a < 0x40
            high += a >= 0xC0
            most = max(most, a)
        return low, high, most

    def beta(items):
        total = 0
        for idx in items:
            total += idx
        msg = ""
        try:
            raise ValueError("x")
        except ValueError as err:
            msg = str(err)
        with open(nothing) as fh:
            pass
        import math as mm
        return total, msg, mm.floor(2.5)

    def gamma(a, b):
        first, *rest = a
        (x, y), z = (b, 1), 2
        return first, rest, x, y, z

    low, high, most = alpha(t)
    total, msg, fl = beta(t)
    idx = 5
    err = 6
    fh = 7
    mm = 8
    first = 9
    x = 10
    out = [low, high, most, total, msg, fl, idx, err, fh, mm, first, x]
    return out, gamma([1, 2, 3], 4)

r, g = outer([1, 0x80, 0xFF, 3])
assert g[0] == 1 and g[2] == 4 and g[3] == 1 and g[4] == 2
assert r[0] == 2 and r[1] == 1 and r[2] == 0xFF
assert r[3] == 1 + 0x80 + 0xFF + 3 and r[4] == "x" and r[5] == 2
assert r[6:12] == [5, 6, 7, 8, 9, 10] or tuple(r[6:12]) == (5, 6, 7, 8, 9, 10)
print("ok")
