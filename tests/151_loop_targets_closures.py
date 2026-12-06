# The targets of `for a, b in ...` live after the loop (function and top level), and closures built in a
# loop see the variable as CPython does: late binding, one variable for the whole loop.
for a, b in [(1, 2), (3, 4)]:
    pass
assert (a, b) == (3, 4)

for i, (p, q) in enumerate([(5, 6), (7, 8)]):
    pass
assert (i, p, q) == (1, 7, 8)

for k, v in {"x": 1}.items():
    pass
assert (k, v) == ("x", 1)

def after():
    for a, b in [(1, 2), (3, 4)]:
        pass
    return a, b
assert after() == (3, 4)

def after_nested():
    for i, (x, y) in enumerate([(1, 2), (3, 4), (5, 6)]):
        pass
    return i, x, y
assert after_nested() == (2, 5, 6)

def after_break():
    for a, b in [(1, 2), (3, 4), (5, 6)]:
        if a == 3:
            break
    return a, b
assert after_break() == (3, 4)

def keeps_old():
    a, b = "old", "older"
    for a, b in []:
        pass
    return a, b
assert keeps_old() == ("old", "older")

def partly_declared():
    x = 0
    y = 1
    z = 2
    for y, x in [(10, 20), (30, 40)]:
        pass
    return x, y, z
assert partly_declared() == (40, 30, 2)

def with_underscore():
    for _, item in [(1, "a"), (2, "b")]:
        pass
    return item
assert with_underscore() == "b"

def three(rows):
    for r, g, b in rows:
        pass
    return r + g + b
assert three([(1, 2, 3), (10, 20, 30)]) == 60

def late_lambdas():
    fs = []
    for i in range(3):
        fs.append(lambda: i)
    return [f() for f in fs]
assert late_lambdas() == [2, 2, 2]

def late_defs():
    out = []
    for i in range(3):
        def g():
            return i
        out.append(g)
    return [g() for g in out]
assert late_defs() == [2, 2, 2]

def late_pairs():
    hs = []
    for a, b in [(1, 2), (3, 4)]:
        hs.append(lambda: a + b)
    return [h() for h in hs]
assert late_pairs() == [7, 7]

def bound_by_default():
    out = []
    for i in range(3):
        out.append(lambda x=i: x)
    return [g() for g in out]
assert bound_by_default() == [0, 1, 2]

def late_value():
    x = 1
    def g():
        return x
    x = 2
    return g()
assert late_value() == 2

hooks = []
for name, fn in [("a", lambda: 1), ("b", lambda: 2)]:
    hooks.append(lambda: name)
assert [h() for h in hooks] == ["b", "b"]
print("ok")
