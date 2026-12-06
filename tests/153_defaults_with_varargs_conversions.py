# A keyword call of a function with *args fills the defaults of the positional parameters (97);
# conversions and ** with bad operands raise what CPython raises (45, 46).
def f(a=1, *x, **kw):
    return a, list(x), kw

assert f(k=2) == (1, [], {"k": 2})
assert f(5, 6, k=2) == (5, [6], {"k": 2})

def d(a, b=2, *rest, **kw):
    return a, b, list(rest), kw

assert d(1, k=1) == (1, 2, [], {"k": 1})
assert d(b=9, a=1) == (1, 9, [], {})

class C:
    def m(self, a=1, *x, **kw):
        return a, list(x), kw

assert C().m(k=3) == (1, [], {"k": 3})

def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    return False

assert raises(TypeError, lambda: float(None))
assert raises(TypeError, lambda: int(None))
assert raises(TypeError, lambda: float([]))
assert raises(ValueError, lambda: float("x"))
assert raises(ValueError, lambda: int("x"))
assert raises(ValueError, lambda: chr(-1))
assert raises(ValueError, lambda: chr(0x110000))
assert chr(65) == "A" and ord("A") == 65
assert raises(TypeError, lambda: ord("ab"))
assert raises(ZeroDivisionError, lambda: 0 ** -1)
assert raises(ZeroDivisionError, lambda: 0.0 ** -2)
assert 2 ** -1 == 0.5
assert raises(TypeError, lambda: [1] < 2)
assert raises(TypeError, lambda: "a" < 1)
assert raises(TypeError, lambda: None < 1)
assert raises(TypeError, lambda: sorted([1, "a"]))
assert int("7") == 7 and float("1e3") == 1000.0 and int(" 7 ") == 7
print("ok")
