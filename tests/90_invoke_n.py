class P:
    def two(self):
        return 1, 2

    def pack(self):
        return [3, 4]

def local():
    a, b = "x y".split()
    assert a == "x" and b == "y"
    p = P()
    c, d = p.two()
    assert c == 1 and d == 2
    e, f = p.pack()
    assert e == 3 and f == 4
    g, h = {"k": (5, 6)}.get("k")
    assert g == 5 and h == 6
    i, j = P.two(p)
    assert i == 1 and j == 2

def err(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"

def few():
    a, b, c = "a b".split()

def many():
    a, b = "a b c".split()

local()
a, b = "p q".split()
assert a == "p" and b == "q"
assert err(few) == "ValueError: not enough values to unpack (expected 3, got 2)"
assert err(many) == "ValueError: too many values to unpack (expected 2)"
print("ok")
