def check(got, want):
    if got != want:
        raise AssertionError("got " + repr(got) + " want " + repr(want))

def raises(fn):
    try:
        fn()
    except TypeError:
        return True
    return False

class Plain:
    pass

def values():
    return [1, 2.5, True, "a", None, [1], {1: 2}, {1}, Plain()]

def kind(v):
    if isinstance(v, (int, float)):
        return "num"
    return type(v).__name__

def lt(a, b): return a < b
def le(a, b): return a <= b
def gt(a, b): return a > b
def ge(a, b): return a >= b

def if_lt(a, b):
    if a < b:
        return True
    return False
def if_le(a, b):
    if a <= b:
        return True
    return False
def if_gt(a, b):
    if a > b:
        return True
    return False
def if_ge(a, b):
    if a >= b:
        return True
    return False

ordered = ["num", "str", "list", "set"]
for a in values():
    for b in values():
        same = kind(a) == kind(b) and kind(a) in ordered
        for op in [lt, le, gt, ge, if_lt, if_le, if_gt, if_ge]:
            check((kind(a), kind(b), raises(lambda: op(a, b))), (kind(a), kind(b), not same))

def imm(x):
    n = 0
    if x < 5:
        n += 1
    if x <= 5:
        n += 2
    if x > 5:
        n += 4
    if x >= 5:
        n += 8
    if 5 < x:
        n += 16
    return n

check([imm(4), imm(5), imm(6), imm(4.5), imm(True)], [3, 10, 28, 3, 3])
for bad in ["a", None, [1], Plain()]:
    check(raises(lambda: imm(bad)), True)
    check(raises(lambda: bad < 5), True)
    check(raises(lambda: 5 >= bad), True)

check(raises(lambda: sorted([None, 1])), True)
check(raises(lambda: [2, "a", 1].sort()), True)
check(raises(lambda: max("a", 1)), True)
check(raises(lambda: min([1, None])), True)
check(raises(lambda: sorted([Plain(), Plain()])), True)
check(raises(lambda: [1, "a"] < [1, 2]), True)
check(raises(lambda: sorted([(1, Plain()), (1, Plain())])), True)

check(([1, 2] < [1, 3], [1, 2] <= [1, 2], [1] < [1, 0], [2] <= [1], ["a", 5] < ["b", None]), (True, True, True, False, True))
if [2] <= [1]:
    raise AssertionError("[2] <= [1]")
check(({1} < {1, 2}, {1, 2} < {1, 2}, {1, 2} <= {1, 2}, {1, 2} > {1}, {3} <= {1, 2}, {1} >= {2}),
      (True, False, True, True, False, False))
nan = float("nan")
check((nan < 1.0, nan >= 1.0, [nan] == [1.0], sorted([2, 1.5, True, 3])), (False, False, False, [True, 1.5, 2, 3]))

class Less:
    def __init__(self, n):
        self.n = n
    def __lt__(self, o):
        return self.n < o.n

class More:
    def __init__(self, n):
        self.n = n
    def __gt__(self, o):
        return self.n > o.n

for cls in [Less, More]:
    xs = [cls(3), cls(1), cls(2)]
    check([v.n for v in sorted(xs)], [1, 2, 3])
    xs.sort(reverse=True)
    check([v.n for v in xs], [3, 2, 1])
    check((max(xs).n, min(xs).n), (3, 1))
    check(raises(lambda: xs[0] <= xs[1]), True)
check([p[1].n for p in sorted([(1, Less(2)), (0, Less(9)), (1, Less(1))])], [9, 1, 2])
check(("a\0b" < "a\0c", "a\0c" <= "a\0b", "a" < "a\0"), (True, False, True))
print("ok")
